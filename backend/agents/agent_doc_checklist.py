"""
Agent: Document Checklist Generator
Runs after Agent 1 (Profile Parser).

Given a structured profile, asks Gemini to generate a tailored document
checklist for grant applications — ranked into required vs. suggested tiers.
The checklist adapts to org type, industry, stage, and location.
"""

import json
import os
from typing import Callable

from google import genai
from dotenv import load_dotenv

load_dotenv()

AGENT_NAME = "Document Advisor"

SYSTEM_PROMPT = """\
You are a grant application advisor. Given a nonprofit or startup organization's profile,
generate a tailored checklist of documents they should prepare before applying for grants.

The checklist must reflect the specific org type, industry, stage, and location —
a solar energy startup needs different docs than a food-security nonprofit.

Return ONLY a valid JSON object with exactly these fields:

{
  "org_summary": string (1 sentence describing what type of org this is),
  "required_documents": [
    {
      "name": string,
      "description": string (what this document is, 1 sentence),
      "reason": string (why grant reviewers require it, 1 sentence),
      "rank": number (1 = most critical, ascending)
    }
  ],
  "suggested_documents": [
    {
      "name": string,
      "description": string,
      "reason": string (which grant types or funders typically ask for this),
      "rank": number (1 = most commonly requested, ascending)
    }
  ]
}

Rules:
- required_documents: documents that virtually all grant funders will ask for given this org type.
  Include items like tax filings, IRS determination letters, financial statements, EIN documentation —
  calibrated to the org type and stage. A pre-launch org won't have audited financials yet; say so.
- suggested_documents: documents that some funders require but are not universal —
  things like board lists, logic models, letters of support, industry-specific permits or licenses.
- Be specific to the industry. A pharmaceutical org needs FDA-related docs. A solar company needs
  interconnection agreements and permits. A food nonprofit needs health permits if distributing food.
- Do not list generic filler documents. Every item must be relevant to this specific org.
- Rank 1 within each tier is the single most important document.
- Return ONLY the JSON. No markdown, no prose, no code fences.
"""


def _build_prompt(profile: dict) -> str:
    loc = profile.get("location") or {}
    city = loc.get("city") or ""
    state = loc.get("state") or ""
    location_str = ", ".join(filter(None, [city, state])) or "Unknown"

    certifications = profile.get("certifications") or []
    tags = profile.get("industry_tags") or []
    missing = profile.get("missing_flags") or []

    return f"""Organization profile:
- Org type: {profile.get("org_type") or "unknown"}
- Org stage: {profile.get("org_stage") or "unknown"}
- Location: {location_str}
- Mission: {profile.get("mission") or "not specified"}
- Industry tags: {", ".join(tags) if tags else "not specified"}
- Certifications already held: {", ".join(certifications) if certifications else "none"}
- Known missing info: {", ".join(missing) if missing else "none"}

Generate the document checklist for this organization."""


def _parse_response(raw: str) -> dict:
    text = raw.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        inner = [l for l in lines if not l.strip().startswith("```")]
        text = "\n".join(inner).strip()
    return json.loads(text)


def build_doc_checklist(profile: dict, emit: Callable) -> dict:
    """
    Generate a tailored grant document checklist from a structured profile.

    Args:
        profile: validated dict from parse_profile() (Agent 1).
        emit: callback(agent_name: str, status: str, message: str)

    Returns:
        Checklist dict with 'required_documents' and 'suggested_documents' arrays.

    Raises:
        RuntimeError: if Gemini call or JSON parse fails.
    """
    emit(AGENT_NAME, "thinking", "Analyzing org profile to build document checklist...")

    org_type = profile.get("org_type") or "organization"
    tags = profile.get("industry_tags") or []
    industry_hint = f" ({tags[0]})" if tags else ""
    emit(
        AGENT_NAME,
        "thinking",
        f"Generating checklist for {org_type}{industry_hint}...",
    )

    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])

    try:
        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=_build_prompt(profile),
            config={"system_instruction": SYSTEM_PROMPT},
        )
        raw = response.text.strip()
    except Exception as e:
        emit(AGENT_NAME, "error", f"Gemini API error: {e}")
        raise RuntimeError(f"Document checklist generation failed: {e}") from e

    try:
        checklist = _parse_response(raw)
    except json.JSONDecodeError as e:
        emit(AGENT_NAME, "error", f"Failed to parse checklist JSON: {e}")
        raise RuntimeError(f"Gemini returned malformed JSON for checklist: {e}") from e

    req_count = len(checklist.get("required_documents") or [])
    sug_count = len(checklist.get("suggested_documents") or [])

    emit(
        AGENT_NAME,
        "thinking",
        f"Found {req_count} required documents, {sug_count} suggested documents \u2713",
    )
    emit(AGENT_NAME, "done", f"Document checklist ready ({req_count} required, {sug_count} suggested) \u2713")

    return checklist
