"""
Agent 3: Readiness / Eligibility Checker
Owner: Tenzin

Input:  UserProfile + list[GrantObject] (all matches from Agent 2)
Output: list[ReadinessResult] — one per grant, in same order as input

Uses K2-Think-v2 — reasoning model suits eligibility analysis.
"""
import json
from typing import Callable
from models import UserProfile, GrantObject, ReadinessResult, SSEEvent
from llm import call_k2


def _build_prompt(profile: UserProfile, grant: GrantObject) -> str:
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

## Task
Assess eligibility carefully. Use the structured requirement fields above — do not guess.

Classify blockers:
- hard_blockers: requirements the applicant definitively fails right now (e.g. 501c3 required but status is pending)
- soft_blockers: things that reduce chances but are not disqualifying (e.g. missing a preferred document)

Score readiness 0–100:
- Start at 100
- Subtract 25 per hard blocker
- Subtract 10 per soft blocker
- Minimum 0

Eligibility:
- "likely_eligible" if readiness_score >= 70 and no hard blockers
- "maybe" if readiness_score >= 40 or only soft blockers
- "not_eligible" if hard blockers make the application impossible right now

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


async def _check_one(profile: UserProfile, grant: GrantObject, emit: Callable, index: int, total: int) -> ReadinessResult | None:
    await emit(SSEEvent(
        agent="Readiness Checker",
        status="thinking",
        message=f"Checking eligibility for grant {index + 1}/{total}: {grant.name}...",
    ))

    prompt = _build_prompt(profile, grant)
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


async def run(profile: UserProfile, grants: list[GrantObject], emit: Callable) -> list[ReadinessResult]:
    total = len(grants)

    await emit(SSEEvent(
        agent="Readiness Checker",
        status="thinking",
        message=f"Checking eligibility for {total} grant(s)...",
    ))

    results: list[ReadinessResult] = []
    for i, grant in enumerate(grants):
        result = await _check_one(profile, grant, emit, i, total)
        if result is not None:
            results.append(result)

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
