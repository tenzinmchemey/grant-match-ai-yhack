"""
Agent 3: Readiness / Eligibility Checker
Owner: Tenzin

Input:  UserProfile + list[GrantObject] (all matches from Agent 2)
Output: list[ReadinessResult] — one per grant, in same order as input

Uses K2-Think-v2 — reasoning model suits eligibility analysis.
"""
import asyncio
import json
from typing import Callable
from models import UserProfile, GrantObject, ReadinessResult, SSEEvent
from llm import call_k2


def _build_doc_checklist_section(doc_checklist: dict | None, confirmed_docs: list[str] | None) -> str:
    """Build the document cross-reference block to inject into the prompt."""
    if not doc_checklist:
        return ""

    required = doc_checklist.get("required_documents") or []
    suggested = doc_checklist.get("suggested_documents") or []
    confirmed_set = {d.lower().strip() for d in (confirmed_docs or [])}

    lines = ["\n## Document Checklist Cross-Reference"]

    if not confirmed_docs:
        lines.append(
            "The applicant has NOT confirmed which documents they have yet. "
            "Treat all required documents (rank 1–3) as soft blockers until confirmed."
        )
    else:
        lines.append(f"Applicant confirmed they have: {', '.join(confirmed_docs) if confirmed_docs else 'none'}\n")

    if required:
        lines.append("Required documents for this org type (cross-referenced against confirmed list):")
        for doc in sorted(required, key=lambda d: d.get("rank", 99)):
            name = doc.get("name", "")
            rank = doc.get("rank", "?")
            has_it = name.lower().strip() in confirmed_set
            status = "CONFIRMED" if has_it else "MISSING"
            blocker_note = ""
            if not has_it and confirmed_docs is not None:
                blocker_note = " ← hard blocker" if rank <= 3 else " ← soft blocker"
            lines.append(f"  - [rank {rank}] {name} — {status}{blocker_note}")

    if suggested:
        lines.append("\nSuggested documents (flag as soft blockers only if this specific grant requires them):")
        for doc in sorted(suggested, key=lambda d: d.get("rank", 99)):
            name = doc.get("name", "")
            has_it = name.lower().strip() in confirmed_set
            status = "CONFIRMED" if has_it else "NOT CONFIRMED"
            lines.append(f"  - [rank {doc.get('rank', '?')}] {name} — {status}")

    lines.append(
        "\nDocument scoring adjustment:"
        "\n- Each MISSING required document (rank 1–3) that the grant needs → add as hard_blocker and subtract 20 pts"
        "\n- Each MISSING required document (rank 4+) → add as soft_blocker and subtract 10 pts"
        "\n- Missing suggested document only if explicitly in grant.required_documents → soft_blocker, subtract 5 pts"
    )

    return "\n".join(lines)


def _build_prompt(profile: UserProfile, grant: GrantObject, doc_checklist: dict | None = None, confirmed_docs: list[str] | None = None) -> str:
    doc_section = _build_doc_checklist_section(doc_checklist, confirmed_docs)

    return f"""You are a grant eligibility analyst. Given a user's project profile and a grant's structured requirements, determine whether the user is eligible to apply.

## Grant Requirements
- Name: {grant.name}
- Funder: {grant.funder}
- Grant type: {grant.grant_type}
- Eligible org types: {", ".join(grant.org_types)}
- Eligible states: {", ".join(grant.eligible_states) if grant.eligible_states else "nationwide"}
- Eligible cities: {", ".join(grant.eligible_cities) if grant.eligible_cities else "any"}
- 501(c)(3) required: {"Yes" if grant.c501c3_required is True else "No" if grant.c501c3_required is False else "Unknown — treat as soft blocker if org_stage is pre-launch or early"}
- EIN required: {"Yes" if grant.ein_required is True else "No" if grant.ein_required is False else "Unknown — treat as soft blocker"}
- Required documents: {", ".join(grant.required_documents)}
- Requirements text: {grant.requirements}

## Applicant Profile
- Project: {profile.project_name}
- Org type: {profile.org_type}
- Org stage: {profile.org_stage}
- Location: {profile.location.get("city")}, {profile.location.get("state")}
- Mission: {profile.mission}
- Industry tags: {", ".join(profile.industry_tags)}
- Funding goal: ${profile.funding_goal:,.0f}
- Certifications held: {", ".join(profile.certifications) if profile.certifications else "none"}
- Known missing info: {", ".join(profile.missing_flags) if profile.missing_flags else "none"}
{doc_section}
## Task
Assess eligibility carefully. Use the structured requirement fields above — do not guess.

Classify blockers:
- hard_blockers: requirements the applicant definitively fails right now (e.g. 501c3 required but status is pending, or a rank 1–3 required document is confirmed missing)
- soft_blockers: things that reduce chances but are not disqualifying (e.g. missing a preferred document, or higher-ranked optional docs not yet confirmed)

Score readiness 0–100:
- Start at 100
- Subtract 25 per hard blocker (eligibility/org type failures)
- Subtract 20 per missing required document rank 1–3 (if confirmed_docs were provided)
- Subtract 10 per soft blocker or missing required document rank 4+
- Minimum 0

Eligibility:
- "likely_eligible" if readiness_score >= 70 and no hard blockers
- "maybe" if readiness_score >= 40 or only soft blockers
- "not_eligible" if hard blockers make the application impossible right now

Populate missing_documents with the names of any required or grant-specific documents that are not confirmed.

Output ONLY a valid JSON object matching this exact schema — no explanation, no markdown fences:
{{
  "grant": "<grant name>",
  "eligibility": "likely_eligible" | "maybe" | "not_eligible",
  "readiness_score": <int 0-100>,
  "hard_blockers": ["<string>", ...],
  "soft_blockers": ["<string>", ...],
  "missing_documents": ["<string>", ...],
  "missing_profile_fields": ["<string>", ...],
  "verdict": "<one plain-English sentence the user will read>"
}}"""


async def _check_one(
    profile: UserProfile,
    grant: GrantObject,
    emit: Callable,
    index: int,
    total: int,
    doc_checklist: dict | None = None,
    confirmed_docs: list[str] | None = None,
) -> ReadinessResult | None:
    await emit(SSEEvent(
        agent="Readiness Checker",
        status="thinking",
        message=f"Checking eligibility for grant {index + 1}/{total}: {grant.name}...",
    ))

    prompt = _build_prompt(profile, grant, doc_checklist=doc_checklist, confirmed_docs=confirmed_docs)
    raw = await call_k2(prompt)

    result = _parse_result(raw)
    if result is None:
        raw = await call_k2(prompt + "\n\nCRITICAL: output only raw JSON, no other text.")
        result = _parse_result(raw)

    if result is None:
        await emit(SSEEvent(
            agent="Readiness Checker",
            status="thinking",
            message=f"Could not parse result for {grant.name} — skipping.",
        ))
        return None

    await emit(SSEEvent(
        agent="Readiness Checker",
        status="thinking",
        message=f"{grant.name}: {result.eligibility.replace('_', ' ').title()} | Score: {result.readiness_score}/100",
    ))

    return result


async def run(
    profile: UserProfile,
    grants: list[GrantObject],
    emit: Callable,
    doc_checklist: dict | None = None,
    confirmed_docs: list[str] | None = None,
) -> list[ReadinessResult]:
    total = len(grants)

    if doc_checklist and confirmed_docs is not None:
        confirmed_count = len(confirmed_docs)
        required_count = len(doc_checklist.get("required_documents") or [])
        await emit(SSEEvent(
            agent="Readiness Checker",
            status="thinking",
            message=f"Cross-referencing {confirmed_count} confirmed documents against {required_count} required...",
        ))

    await emit(SSEEvent(
        agent="Readiness Checker",
        status="thinking",
        message=f"Checking eligibility for {total} grant(s)...",
    ))

    # Fire all K2 eligibility checks concurrently — one API call per grant, all in parallel
    tasks = [
        _check_one(profile, grant, emit, i, total, doc_checklist=doc_checklist, confirmed_docs=confirmed_docs)
        for i, grant in enumerate(grants)
    ]
    raw_results = await asyncio.gather(*tasks)
    results: list[ReadinessResult] = [r for r in raw_results if r is not None]

    eligible_count = sum(1 for r in results if r.eligibility == "likely_eligible")
    maybe_count = sum(1 for r in results if r.eligibility == "maybe")

    await emit(SSEEvent(
        agent="Readiness Checker",
        status="thinking",
        message=f"Done — {eligible_count} likely eligible, {maybe_count} maybe, {total - eligible_count - maybe_count} not eligible",
    ))

    await emit(SSEEvent(
        agent="Readiness Checker",
        status="done",
        result=[r.model_dump() for r in results],
    ))

    return results


def _parse_result(raw: str) -> ReadinessResult | None:
    try:
        text = raw.strip()
        if text.startswith("```"):
            text = text.split("```")[1]
            if text.startswith("json"):
                text = text[4:]
            text = text.strip()

        data = json.loads(text)
        return ReadinessResult(**data)
    except Exception:
        return None
