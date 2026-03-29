"""
Agent 1 — Profile Parser
Converts freeform user text into a validated structured profile dict.
"""

import json
import os
from typing import Callable

import anthropic
from dotenv import load_dotenv

load_dotenv()

AGENT_NAME = "Profile Parser"

SYSTEM_PROMPT = """\
You are a structured data extractor. Given a freeform description of a project or organization,
extract the key details and return ONLY a valid JSON object with exactly these fields:

{
  "project_name": string or null,
  "org_type": string (one of: "nonprofit", "startup", "individual", "government", "other") or null,
  "org_stage": string (one of: "idea", "pre-launch", "early-stage", "established") or null,
  "location": {
    "city": string or null,
    "state": string or null,
    "country": string (default "US")
  },
  "mission": string or null,
  "industry_tags": [string],
  "funding_goal": number or null,
  "funding_purpose": string or null,
  "demographics_served": [string],
  "certifications": [string],
  "org_founding_date": string or null,
  "team_size": number or null,
  "missing_flags": [string]
}

Rules:
- Set fields to null if not mentioned. Do NOT guess or invent values.
- missing_flags: list every key field the user did NOT mention
  (e.g. "EIN not mentioned", "501(c)(3) status not confirmed", "team size not provided").
- Return ONLY the JSON object. No markdown, no prose, no code fences.
"""


def _call_claude(user_text: str) -> str:
    """Call Claude and return the raw text response."""
    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    message = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=1024,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_text}],
    )
    return message.content[0].text.strip()


def _parse_json_response(raw: str) -> dict:
    """
    Safely parse JSON from Claude's response.
    Strips accidental markdown fences if present.
    """
    text = raw.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        # drop opening fence (```json or ```) and closing fence
        inner = [l for l in lines if not l.strip().startswith("```")]
        text = "\n".join(inner).strip()
    return json.loads(text)


def _validate_required_fields(profile: dict) -> list[str]:
    """
    Return a list of human-readable error messages for any required field
    that is null/empty. Returns empty list if all required fields are present.
    """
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
              status is one of: "thinking", "done", "error"

    Returns:
        Structured profile dict.

    Raises:
        ValueError: if required fields (location, org_type, mission) are missing.
    """
    emit(AGENT_NAME, "thinking", "Starting profile extraction...")

    try:
        raw_response = _call_claude(user_text)
    except anthropic.APIError as e:
        emit(AGENT_NAME, "error", f"Claude API error: {e}")
        raise

    emit(AGENT_NAME, "thinking", "Parsing structured data from Claude response...")

    try:
        profile = _parse_json_response(raw_response)
    except json.JSONDecodeError as e:
        emit(AGENT_NAME, "error", f"Failed to parse Claude response as JSON: {e}")
        raise ValueError(f"Claude returned malformed JSON: {e}") from e

    # Validate required fields
    errors = _validate_required_fields(profile)
    if errors:
        missing = "; ".join(errors)
        emit(AGENT_NAME, "error", f"Required fields missing: {missing}")
        raise ValueError(
            f"Could not extract required information from your description. "
            f"Please clarify: {missing}."
        )

    # Emit what was successfully identified
    loc = profile.get("location", {})
    location_str = ", ".join(filter(None, [loc.get("city"), loc.get("state")]))
    emit(
        AGENT_NAME,
        "thinking",
        f"Identified: {profile.get('org_type')}, {location_str}, "
        f"{profile.get('industry_tags', ['unknown focus'])[0]} focus \u2713",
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
