"""
Agent 4: Grant Writer
Owner: Tenzin

Input:  UserProfile + GrantObject + ReadinessResult (from Agent 3)
Output: dict — { grant_name, grant_funder, grant_url, grant_amount,
                  eligibility, eligibility_label, readiness_score, verdict,
                  hard_blockers, qa_pairs, questions_source }

  qa_pairs: [{ question: str, answer: str }, ...]

Scrapes the grant URL for explicit application questions.
Falls back to GENERIC_APPLICATION_QUESTIONS if none found (typical).
Answers every question in a single Gemini call using the applicant profile.
"""
from __future__ import annotations
import re
import json
import httpx
from typing import Callable
from models import UserProfile, GrantObject, ReadinessResult, SSEEvent
from llm import call_gemini

ELIGIBILITY_LABELS = {
    "likely_eligible": "Likely Eligible",
    "maybe":           "Maybe Eligible",
    "not_eligible":    "Not Eligible",
}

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


def _strip_html(html: str) -> str:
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
    try:
        headers = {"User-Agent": "Mozilla/5.0 (compatible; GrantMatchBot/1.0)"}
        async with httpx.AsyncClient(timeout=15, follow_redirects=True) as client:
            resp = await client.get(url, headers=headers)
        if resp.status_code != 200 or "html" not in resp.headers.get("content-type", ""):
            return None
        return _strip_html(resp.text)[:12_000]
    except Exception:
        return None


async def _extract_application_questions(page_text: str, grant_name: str) -> list[str] | None:
    prompt = f"""You are reviewing the webpage for a grant called "{grant_name}".

Extract every explicit application question that applicants must answer.
Return ONLY a JSON array of question strings, e.g.: ["Question 1?", "Question 2?", ...]
If there are no explicit application questions, return exactly: []

Page text:
{page_text}"""
    try:
        raw = await call_gemini(prompt)
        match = re.search(r"\[.*?\]", raw, re.DOTALL)
        if not match:
            return None
        questions = json.loads(match.group(0))
        questions = [q for q in questions if isinstance(q, str) and q.strip()]
        return questions if questions else None
    except Exception:
        return None


async def _answer_questions(
    questions: list[str],
    profile: UserProfile,
    grant: GrantObject,
    readiness: ReadinessResult,
) -> list[str]:
    """
    Single Gemini call — answers all questions using the applicant's profile.
    Returns a list of answer strings in the same order as questions.
    Falls back to empty strings on any error so the pipeline never crashes.
    """
    blocker_note = ""
    if readiness.hard_blockers:
        blockers = "; ".join(readiness.hard_blockers)
        blocker_note = f"\nNOTE: The applicant has these hard blockers: {blockers}. Acknowledge them honestly where relevant (e.g. 'pending 501(c)(3) determination')."

    numbered_questions = "\n".join(f"{i + 1}. {q}" for i, q in enumerate(questions))

    prompt = f"""You are filling out a grant application on behalf of the following organization.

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
{blocker_note}

## Questions to Answer
{numbered_questions}

Instructions:
- Answer each question using specific details from the applicant profile above
- 2–4 sentences per answer — concise but substantive
- Use the actual project name, city, dollar amounts, and mission
- Do NOT use generic filler phrases

Return ONLY a JSON array of answer strings in the same order as the questions:
["Answer 1", "Answer 2", ...]"""

    try:
        raw = await call_gemini(prompt)
        match = re.search(r"\[.*\]", raw, re.DOTALL)
        if not match:
            return ["" for _ in questions]
        answers = json.loads(match.group(0))
        if not isinstance(answers, list):
            return ["" for _ in questions]
        # Pad or trim to match question count
        answers = [str(a) for a in answers]
        while len(answers) < len(questions):
            answers.append("")
        return answers[: len(questions)]
    except Exception:
        return ["" for _ in questions]


async def run(profile: UserProfile, grant: GrantObject, readiness: ReadinessResult, emit: Callable) -> dict:
    await emit(SSEEvent(
        agent="Grant Writer",
        status="thinking",
        message=f"Looking up application questions for {grant.name}...",
    ))

    # --- Step 1: scrape grant URL for questions ---
    application_questions: list[str] = GENERIC_APPLICATION_QUESTIONS
    questions_source = "generic"

    if grant.url:
        await emit(SSEEvent(
            agent="Grant Writer",
            status="thinking",
            message="Scraping grant page for application questions...",
        ))
        page_text = await _scrape_grant_url(grant.url)

        if page_text:
            extracted = await _extract_application_questions(page_text, grant.name)
            if extracted:
                application_questions = extracted
                questions_source = "scraped"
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

    # --- Step 2: answer all questions from the applicant profile ---
    await emit(SSEEvent(
        agent="Grant Writer",
        status="thinking",
        message=f"Drafting answers to {len(application_questions)} questions...",
    ))

    answers = await _answer_questions(application_questions, profile, grant, readiness)

    qa_pairs = [
        {"question": q, "answer": a}
        for q, a in zip(application_questions, answers)
    ]

    # --- Step 3: emit result ---
    result = {
        "grant_name":        grant.name,
        "grant_funder":      grant.funder,
        "grant_url":         grant.url,
        "grant_amount":      grant.amount_text,
        "eligibility":       readiness.eligibility,
        "eligibility_label": ELIGIBILITY_LABELS.get(readiness.eligibility, readiness.eligibility),
        "readiness_score":   readiness.readiness_score,
        "verdict":           readiness.verdict,
        "hard_blockers":     readiness.hard_blockers,
        "qa_pairs":          qa_pairs,
        "questions_source":  questions_source,
    }

    await emit(SSEEvent(
        agent="Grant Writer",
        status="done",
        result=result,
    ))

    return result
