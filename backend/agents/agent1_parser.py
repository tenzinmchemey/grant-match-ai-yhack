"""
Agent 1 — Profile Parser
Converts freeform user text into a validated structured profile dict.

Uses Gemini 2.5 Flash with response_schema (constrained decoding) — Gemini is
forced at the API level to return JSON that matches the schema, eliminating
parse failures from prose contamination or malformed output.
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

AGENT_NAME = "Profile Parser"

# ---------------------------------------------------------------------------
# Response schema — passed to Gemini for constrained decoding.
# Gemini guarantees the output matches this structure at the model level.
# ---------------------------------------------------------------------------

class _Location(_Base):
    city: str | None = None
    state: str | None = None
    country: str = "US"

class _ProfileSchema(_Base):
    project_name: str | None = None
    org_type: str | None = None
    org_stage: str | None = None
    location: _Location = _Field(default_factory=_Location)
    mission: str | None = None
    industry_tags: list[str] = _Field(default_factory=list)
    funding_goal: float | None = None
    funding_purpose: str | None = None
    demographics_served: list[str] = _Field(default_factory=list)
    certifications: list[str] = _Field(default_factory=list)
    org_founding_date: str | None = None
    team_size: int | None = None
    missing_flags: list[str] = _Field(default_factory=list)


SYSTEM_PROMPT = """\
You are a structured data extractor. Given a freeform description of a project or organization,
extract the key details and populate the response schema.

Rules:
- Set fields to null if not mentioned. Do NOT guess or invent values.
- missing_flags: list every key field the user did NOT mention
  (e.g. "EIN not mentioned", "501(c)(3) status not confirmed", "team size not provided").
- org_type must be one of: "nonprofit", "startup", "individual", "government", "other"
- org_stage must be one of: "idea", "pre-launch", "early-stage", "established"
"""


@retry(stop=stop_after_attempt(3), wait=wait_exponential(min=2, max=10), reraise=True)
def _call_gemini(user_text: str) -> str:
    """
    Call Gemini with response_schema enforcement.
    Retries up to 3× on transient errors. The schema guarantees valid JSON output —
    no markdown fences, no prose, no missing fields.
    """
    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=user_text,
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            response_mime_type="application/json",
            response_schema=_ProfileSchema,
        ),
    )
    return response.text.strip()


def _parse_json_response(raw: str) -> dict:
    """Parse JSON from the response. Strips markdown fences as a safety net."""
    text = raw.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        inner = [l for l in lines if not l.strip().startswith("```")]
        text = "\n".join(inner).strip()
    return json.loads(text)


def _validate_required_fields(profile: dict) -> list[str]:
    """Return error messages for any required field that is null/empty."""
    errors: list[str] = []

    loc = profile.get("location") or {}
    if not loc.get("city") and not loc.get("state"):
        errors.append("location (city and/or state) could not be determined")

    if not profile.get("org_type"):
        errors.append("org_type could not be determined (nonprofit, startup, individual, etc.)")

    if not profile.get("mission"):
        errors.append("mission / purpose of the project could not be determined")

    return errors


def parse_profile(user_text: str, emit: Callable) -> dict:
    """
    Parse freeform user text into a validated structured profile.

    Args:
        user_text: raw string from the user describing their project/org.
        emit: callback(agent_name: str, status: str, message: str)

    Returns:
        Structured profile dict.

    Raises:
        ValueError: if required fields (location, org_type, mission) are missing.
    """
    emit(AGENT_NAME, "thinking", "Starting profile extraction...")

    try:
        raw_response = _call_gemini(user_text)
    except Exception as e:
        emit(AGENT_NAME, "error", f"Gemini API error: {e}")
        raise

    emit(AGENT_NAME, "thinking", "Parsing structured data from Gemini response...")

    try:
        profile = _parse_json_response(raw_response)
    except json.JSONDecodeError as e:
        emit(AGENT_NAME, "error", f"Failed to parse Gemini response as JSON: {e}")
        raise ValueError(f"Gemini returned malformed JSON: {e}") from e

    errors = _validate_required_fields(profile)
    if errors:
        missing = "; ".join(errors)
        emit(AGENT_NAME, "error", f"Required fields missing: {missing}")
        raise ValueError(
            f"Could not extract required information from your description. "
            f"Please clarify: {missing}."
        )

    loc = profile.get("location") or {}
    location_str = ", ".join(filter(None, [loc.get("city"), loc.get("state")]))
    emit(
        AGENT_NAME,
        "thinking",
        f"Identified: {profile.get('org_type')}, {location_str}, "
        f"{(profile.get('industry_tags') or ['unknown focus'])[0]} focus \u2713",
    )

    flags = profile.get("missing_flags", [])
    if flags:
        emit(
            AGENT_NAME,
            "thinking",
            f"Missing (flagged for later): {', '.join(flags[:3])} \u2713",
        )

    emit(AGENT_NAME, "done", "Profile extracted successfully \u2713")
    return profile
