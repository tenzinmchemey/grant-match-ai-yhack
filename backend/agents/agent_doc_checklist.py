"""
Agent: Document Checklist Generator
Runs after Agent 1 (Profile Parser), concurrently with Agent 2.

Uses Gemini 2.5 Flash with response_schema (constrained decoding) to guarantee
a well-structured checklist without brittle JSON parsing.
"""

import json
import os
from typing import Callable

from google import genai
from google.genai import types
from pydantic import BaseModel as _Base, Field as _Field
from tenacity import retry, stop_after_attempt, wait_exponential
from dotenv import load_dotenv

load_dotenv()

AGENT_NAME = "Document Advisor"

# ---------------------------------------------------------------------------
# Response schema — enforced at the Gemini API level via constrained decoding
# ---------------------------------------------------------------------------

class _DocItem(_Base):
    name: str
    description: str
    reason: str
    rank: int

class _ChecklistSchema(_Base):
    org_summary: str
    required_documents: list[_DocItem] = _Field(default_factory=list)
    suggested_documents: list[_DocItem] = _Field(default_factory=list)


SYSTEM_PROMPT = """\
You are a grant application advisor. Given a nonprofit or startup organization's profile,
generate a tailored checklist of documents they should prepare before applying for grants.

The checklist must reflect the specific org type, industry, stage, and location —
a solar energy startup needs different docs than a food-security nonprofit.

Rules:
- required_documents: documents that virtually all grant funders will ask for given this org type.
  Calibrated to stage: a pre-launch org won't have audited financials yet; say so.
- suggested_documents: documents that some funders require but are not universal.
- Be specific to the industry. A pharmaceutical org needs FDA-related docs. A solar company needs
  interconnection agreements. A food nonprofit needs health permits if distributing food.
- Do not list generic filler documents. Every item must be relevant to this specific org.
- Rank 1 within each tier is the single most important document.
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


@retry(stop=stop_after_attempt(3), wait=wait_exponential(min=2, max=10), reraise=True)
def _call_gemini(prompt: str) -> str:
    """
    Call Gemini with response_schema enforcement.
    Retries up to 3× on transient errors.
    """
    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt,
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            response_mime_type="application/json",
            response_schema=_ChecklistSchema,
        ),
    )
    return response.text.strip()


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
        RuntimeError: if Gemini call or JSON parse fails after all retries.
    """
    emit(AGENT_NAME, "thinking", "Analyzing org profile to build document checklist...")

    org_type = profile.get("org_type") or "organization"
    tags = profile.get("industry_tags") or []
    industry_hint = f" ({tags[0]})" if tags else ""
    emit(AGENT_NAME, "thinking", f"Generating checklist for {org_type}{industry_hint}...")

    try:
        raw = _call_gemini(_build_prompt(profile))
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

    emit(AGENT_NAME, "thinking", f"Found {req_count} required documents, {sug_count} suggested \u2713")
    emit(AGENT_NAME, "done", f"Document checklist ready ({req_count} required, {sug_count} suggested) \u2713")

    return checklist
