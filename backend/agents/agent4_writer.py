"""
Agent 4: Grant Writer
Owner: Tenzin

Input:  UserProfile + GrantObject + ReadinessResult (from Agent 3)
Output: str (full markdown draft)

Uses Gemini 2.5 Flash — one call per section so frontend can stream sections appearing live.
Tone switches based on grant.grant_type.
"""
from typing import Callable
from models import UserProfile, GrantObject, ReadinessResult, SSEEvent
from llm import call_gemini

SECTIONS = [
    "Project Summary",
    "Problem Statement",
    "Project Description",
    "Community Impact",
    "Use of Funds",
]

TONE_INSTRUCTIONS = {
    "local_foundation": "Use warm, community-focused language. Write in first-person plural (we/our). Emphasize local relationships and community ownership.",
    "federal": "Use formal, professional language. Write in third-person. Emphasize measurable outcomes, evidence-based approaches, and scalability.",
    "state": "Use clear, professional language. Emphasize local economic impact, compliance, and alignment with state priorities.",
    "corporate": "Use concise, results-driven language. Emphasize impact metrics, sustainability, and alignment with the funder's mission.",
}


def _tone(grant_type: str) -> str:
    return TONE_INSTRUCTIONS.get(grant_type, TONE_INSTRUCTIONS["local_foundation"])


def _blocker_context(readiness: ReadinessResult) -> str:
    if not readiness.hard_blockers:
        return ""
    blockers = "; ".join(readiness.hard_blockers)
    return f"\nIMPORTANT: The applicant has the following hard blockers: {blockers}. Where relevant, honestly acknowledge these (e.g. 'pending 501(c)(3) determination') rather than omitting them."


def _section_prompt(section: str, profile: UserProfile, grant: GrantObject, readiness: ReadinessResult) -> str:
    base_context = f"""You are writing a grant application for the following grant.

## Grant
- Name: {grant.name}
- Funder: {grant.funder}
- Amount: {grant.amount_text}
- Requirements: {grant.requirements}

## Applicant
- Project: {profile.project_name}
- Location: {profile.location.get("city")}, {profile.location.get("state")}
- Org type: {profile.org_type} ({profile.org_stage})
- Mission: {profile.mission}
- Funding goal: ${profile.funding_goal:,.0f}
- Industry focus: {", ".join(profile.industry_tags)}
{_blocker_context(readiness)}

## Tone
{_tone(grant.grant_type)}

## Instructions
Write ONLY the "{section}" section of this grant application.
- 2–4 paragraphs
- Be specific — use the actual city, mission, dollar amount, and project name above
- No generic filler phrases
- Output clean markdown (use ## for the section heading)
- Do not include any other sections"""

    return base_context


async def run(profile: UserProfile, grant: GrantObject, readiness: ReadinessResult, emit: Callable) -> str:
    await emit(SSEEvent(
        agent="Grant Writer",
        status="thinking",
        message=f"Drafting proposal for {grant.name}...",
    ))

    sections_markdown: list[str] = []

    for section in SECTIONS:
        await emit(SSEEvent(
            agent="Grant Writer",
            status="thinking",
            message=f"Writing {section}...",
        ))

        prompt = _section_prompt(section, profile, grant, readiness)
        content = await call_gemini(prompt)

        sections_markdown.append(content)

        await emit(SSEEvent(
            agent="Grant Writer",
            status="section",
            section=section,
            content=content,
        ))

    full_draft = "\n\n---\n\n".join(sections_markdown)

    await emit(SSEEvent(
        agent="Grant Writer",
        status="done",
        result=full_draft,
    ))

    return full_draft
