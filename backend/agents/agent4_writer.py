"""
Agent 4: Grant Writer
Owner: Tenzin

Input:  UserProfile + GrantObject + ReadinessResult (from Agent 3)
Output: str (full markdown draft)

Uses Gemini 2.5 Flash — all sections are written in parallel (asyncio.gather) so
the total draft time equals the slowest single section, not the sum of all sections.
Each section is emitted to the frontend as it completes so they appear live.
Tone switches based on grant.grant_type.

Scraping: Before writing, Agent 4 tries to fetch grant.url and extract actual application
questions from the page. If none are found (typical), it falls back to a set of generic
questions that grant programs commonly ask.
"""
import asyncio
import re
import httpx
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

# Generic questions used when no application questions are found on the grant page.
GENERIC_APPLICATION_QUESTIONS = [
    "Describe your organization's mission and history.",
    "What problem or need does your project address in the community?",
    "What are the specific goals and measurable objectives of this project?",
    "Who is the target population, and how many people will benefit?",
    "Describe your implementation plan and timeline.",
    "How will you evaluate and measure the success of this project?",
    "Provide a detailed budget breakdown and explain how grant funds will be used.",
    "How will this project be sustained after the grant period ends?",
    "Describe your organization's capacity and qualifications to carry out this work.",
    "How does this project align with our foundation's priorities?",
]


def _tone(grant_type: str) -> str:
    return TONE_INSTRUCTIONS.get(grant_type, TONE_INSTRUCTIONS["local_foundation"])


def _blocker_context(readiness: ReadinessResult) -> str:
    if not readiness.hard_blockers:
        return ""
    blockers = "; ".join(readiness.hard_blockers)
    return f"\nIMPORTANT: The applicant has the following hard blockers: {blockers}. Where relevant, honestly acknowledge these (e.g. 'pending 501(c)(3) determination') rather than omitting them."


def _strip_html(html: str) -> str:
    """Remove HTML tags and collapse whitespace to get plain text."""
    text = re.sub(r"<script[^>]*>.*?</script>", " ", html, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r"<style[^>]*>.*?</style>", " ", text, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"&nbsp;", " ", text)
    text = re.sub(r"&amp;", "&", text)
    text = re.sub(r"&lt;", "<", text)
    text = re.sub(r"&gt;", ">", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


async def _scrape_grant_url(url: str) -> str | None:
    """
    Fetch the grant page and return stripped plain text (max 12 000 chars).
    Returns None on any error (bad URL, timeout, non-HTML response, etc.).
    """
    try:
        headers = {
            "User-Agent": (
                "Mozilla/5.0 (compatible; GrantMatchBot/1.0; +https://grantmatch.ai)"
            )
        }
        async with httpx.AsyncClient(timeout=15, follow_redirects=True) as client:
            resp = await client.get(url, headers=headers)

        content_type = resp.headers.get("content-type", "")
        if resp.status_code != 200 or "html" not in content_type:
            return None

        plain = _strip_html(resp.text)
        return plain[:12_000]  # keep token usage bounded
    except Exception:
        return None


async def _extract_application_questions(page_text: str, grant_name: str) -> list[str] | None:
    """
    Ask Gemini to pull any explicit application questions out of the scraped page text.
    Returns a list of question strings, or None if none were found.
    """
    prompt = f"""You are reviewing the webpage for a grant called "{grant_name}".

Your task: extract every explicit application question that applicants must answer.
These are questions like "Describe your organization's mission", "What problem does your project solve?", etc.

Return ONLY a JSON array of question strings, e.g.:
["Question 1?", "Question 2?", ...]

If there are no explicit application questions on this page, return exactly: []

Page text:
{page_text}"""

    try:
        raw = await call_gemini(prompt)
        # Find JSON array in response
        match = re.search(r"\[.*?\]", raw, re.DOTALL)
        if not match:
            return None
        import json
        questions = json.loads(match.group(0))
        if not isinstance(questions, list) or len(questions) == 0:
            return None
        # Filter to strings only
        questions = [q for q in questions if isinstance(q, str) and q.strip()]
        return questions if questions else None
    except Exception:
        return None


def _section_prompt(
    section: str,
    profile: UserProfile,
    grant: GrantObject,
    readiness: ReadinessResult,
    application_questions: list[str],
) -> str:
    questions_block = "\n".join(f"- {q}" for q in application_questions)
    return f"""You are writing a grant application for the following grant.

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

## Application Questions (answer these where relevant to this section)
{questions_block}

## Tone
{_tone(grant.grant_type)}

## Instructions
Write ONLY the "{section}" section of this grant application.
- 2–4 paragraphs
- Be specific — use the actual city, mission, dollar amount, and project name above
- Directly address any of the application questions above that are relevant to this section
- No generic filler phrases
- Output clean markdown (use ## for the section heading)
- Do not include any other sections"""


async def run(profile: UserProfile, grant: GrantObject, readiness: ReadinessResult, emit: Callable) -> str:
    await emit(SSEEvent(
        agent="Grant Writer",
        status="thinking",
        message=f"Drafting proposal for {grant.name}...",
    ))

    # --- Step 1: try to scrape the grant URL for application questions ---
    application_questions: list[str] = GENERIC_APPLICATION_QUESTIONS
    scraped_questions_source = "generic"

    if grant.url:
        await emit(SSEEvent(
            agent="Grant Writer",
            status="thinking",
            message=f"Scraping grant page for application questions...",
        ))
        page_text = await _scrape_grant_url(grant.url)

        if page_text:
            extracted = await _extract_application_questions(page_text, grant.name)
            if extracted:
                application_questions = extracted
                scraped_questions_source = "scraped"
                await emit(SSEEvent(
                    agent="Grant Writer",
                    status="thinking",
                    message=f"Found {len(extracted)} application questions on the grant page.",
                ))
            else:
                await emit(SSEEvent(
                    agent="Grant Writer",
                    status="thinking",
                    message="No specific questions found on grant page — using standard questions.",
                ))
        else:
            await emit(SSEEvent(
                agent="Grant Writer",
                status="thinking",
                message="Could not fetch grant page — using standard questions.",
            ))
    else:
        await emit(SSEEvent(
            agent="Grant Writer",
            status="thinking",
            message="No grant URL available — using standard application questions.",
        ))

    # --- Step 2: write all sections in parallel, emit each as it completes ---
    # All 5 Gemini calls are in-flight simultaneously. Total time ≈ slowest section,
    # not the sum. asyncio.gather preserves order in the returned list while each
    # coroutine independently emits its section event when its response arrives.

    async def _write_section(section: str) -> str:
        await emit(SSEEvent(
            agent="Grant Writer",
            status="thinking",
            message=f"Writing {section}...",
        ))
        prompt = _section_prompt(section, profile, grant, readiness, application_questions)
        content = await call_gemini(prompt)
        await emit(SSEEvent(
            agent="Grant Writer",
            status="section",
            section=section,
            content=content,
        ))
        return content

    sections_markdown: list[str] = await asyncio.gather(
        *[_write_section(section) for section in SECTIONS]
    )

    full_draft = "\n\n---\n\n".join(sections_markdown)

    await emit(SSEEvent(
        agent="Grant Writer",
        status="done",
        result=full_draft,
    ))

    return full_draft
