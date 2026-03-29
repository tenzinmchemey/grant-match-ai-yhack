"""
Agent 2 — Grant Finder
Searches for relevant grants using Tavily, scores them with Claude,
and falls back to a static list if live search is insufficient.
"""

import json
import os
from datetime import date
from typing import Callable

import anthropic
from dotenv import load_dotenv
from tavily import TavilyClient

load_dotenv()

AGENT_NAME = "Grant Finder"
MIN_LIVE_RESULTS = 3
MIN_FIT_SCORE = 50
TOP_N = 5

SCORING_SYSTEM_PROMPT = """\
You are a grant analyst. Given a nonprofit/startup profile and a list of grants,
score each grant for fit and return ONLY a valid JSON array.

Each item in the array must have exactly these fields:
{
  "rank": number (1 = best fit),
  "name": string,
  "organization": string,
  "funder_type": string,
  "amount_min": number or null,
  "amount_max": number or null,
  "deadline": string (YYYY-MM-DD) or null,
  "deadline_status": "open" | "closed" | "unknown",
  "link": string or null,
  "eligibility_summary": string,
  "requirements": [string],
  "fit_score": number (0-100),
  "fit_breakdown": {
    "location_match": boolean,
    "org_type_match": boolean,
    "keyword_overlap": [string],
    "funding_range_match": boolean,
    "deadline_valid": boolean
  },
  "fit_reason": string (1-2 sentence explanation),
  "reasoning": string (same as fit_reason, for downstream agents)
}

Fit score rubric (total 100 points):
- Location match (city or state): 25 pts
- Org type eligibility match: 25 pts
- Keyword overlap with profile industry_tags: 20 pts
- Funding range fits profile funding_goal: 15 pts
- Deadline not expired: 15 pts

Rules:
- Only include grants with fit_score >= 50.
- Sort by fit_score descending.
- Return top 5 at most.
- Set deadline_status to "closed" if deadline has passed today's date.
- Return ONLY the JSON array. No markdown, no prose, no code fences.
"""

EXTRACTION_SYSTEM_PROMPT = """\
You are a grant data extractor. Given raw web search results about grants,
extract every distinct grant mentioned and return ONLY a valid JSON array.

Each item must have exactly these fields:
{
  "name": string,
  "organization": string,
  "funder_type": string (one of: local_foundation, state_foundation, national_foundation,
                  federal_government, state_government, corporate, regional_foundation, other),
  "amount_min": number or null,
  "amount_max": number or null,
  "deadline": string (YYYY-MM-DD) or null,
  "link": string or null,
  "eligibility_summary": string,
  "requirements": [string],
  "industry_tags": [string]
}

Rules:
- Only extract real, distinct grants. Do not hallucinate.
- If a field is not mentioned, set it to null or empty list.
- Return ONLY the JSON array. No markdown, no prose, no code fences.
"""


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _get_anthropic_client() -> anthropic.Anthropic:
    return anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])


def _get_tavily_client() -> TavilyClient:
    return TavilyClient(api_key=os.environ["TAVILY_API_KEY"])


def _build_search_queries(profile: dict) -> list[str]:
    """Build 2–3 targeted Tavily queries from the profile."""
    loc = profile.get("location", {})
    city = loc.get("city", "")
    state = loc.get("state", "")
    org_type = profile.get("org_type", "nonprofit")
    tags = profile.get("industry_tags") or []
    tag0 = tags[0] if len(tags) > 0 else "community"
    tag1 = tags[1] if len(tags) > 1 else tag0

    queries = [
        f"{city} {state} {org_type} grant 2025 {tag0}".strip(),
        f"{state} {tag1} foundation funding {org_type} 2025".strip(),
        f"local community grant {state} {org_type} {tag0} 2025".strip(),
    ]
    return [q for q in queries if q.strip()]


def _run_tavily_searches(queries: list[str], emit: Callable) -> list[dict]:
    """Run Tavily searches and return combined raw results."""
    client = _get_tavily_client()
    all_results: list[dict] = []

    for i, query in enumerate(queries, start=1):
        emit(AGENT_NAME, "thinking", f"Searching ({i}/{len(queries)}): {query}")
        try:
            response = client.search(
                query=query,
                search_depth="advanced",
                max_results=5,
                include_answer=True,
            )
            results = response.get("results", [])
            all_results.extend(results)
        except Exception as e:
            emit(AGENT_NAME, "error", f"Tavily search failed for query '{query}': {e}")

    return all_results


def _extract_grants_from_search(raw_results: list[dict], emit: Callable) -> list[dict]:
    """Use Claude to parse raw Tavily results into structured grant objects."""
    if not raw_results:
        return []

    # Condense results into a single text blob for Claude
    snippets = []
    for r in raw_results:
        title = r.get("title", "")
        url = r.get("url", "")
        content = r.get("content", "")
        snippets.append(f"Title: {title}\nURL: {url}\nContent: {content}\n")

    combined_text = "\n---\n".join(snippets)

    client = _get_anthropic_client()
    emit(AGENT_NAME, "thinking", "Extracting structured grant data from search results...")

    message = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=4096,
        system=EXTRACTION_SYSTEM_PROMPT,
        messages=[{"role": "user", "content": combined_text}],
    )
    raw_response = message.content[0].text.strip()

    try:
        grants = _parse_json_array(raw_response)
    except json.JSONDecodeError as e:
        emit(AGENT_NAME, "error", f"Failed to parse extracted grants JSON: {e}")
        return []

    return grants


def _score_grants(profile: dict, grants: list[dict], emit: Callable) -> list[dict]:
    """Use Claude to score and rank grants against the profile."""
    emit(AGENT_NAME, "thinking", f"Scoring {len(grants)} grants against your profile...")

    today = date.today().isoformat()
    payload = {
        "today": today,
        "profile": profile,
        "grants": grants,
    }

    client = _get_anthropic_client()
    message = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=4096,
        system=SCORING_SYSTEM_PROMPT,
        messages=[{"role": "user", "content": json.dumps(payload)}],
    )
    raw_response = message.content[0].text.strip()

    try:
        scored = _parse_json_array(raw_response)
    except json.JSONDecodeError as e:
        emit(AGENT_NAME, "error", f"Failed to parse scored grants JSON: {e}")
        return []

    # Filter low-scoring and sort descending
    filtered = [g for g in scored if g.get("fit_score", 0) >= MIN_FIT_SCORE]
    filtered.sort(key=lambda g: g.get("fit_score", 0), reverse=True)
    return filtered[:TOP_N]


def _load_fallback_grants() -> list[dict]:
    """Load static fallback grants from JSON file."""
    path = os.path.join(os.path.dirname(__file__), "../data/fallback_grants.json")
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _parse_json_array(raw: str) -> list:
    """Safely parse a JSON array from Claude's response, stripping markdown fences."""
    text = raw.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        inner = [l for l in lines if not l.strip().startswith("```")]
        text = "\n".join(inner).strip()
    return json.loads(text)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def find_grants(profile: dict, emit: Callable) -> list[dict]:
    """
    Search for and rank grants based on the structured profile from Agent 1.

    Args:
        profile: validated dict from parse_profile().
        emit: callback(agent_name: str, status: str, message: str)
              status is one of: "thinking", "done", "error"

    Returns:
        List of scored grant dicts sorted by fit_score descending (top 3–5).
    """
    emit(AGENT_NAME, "thinking", "Starting grant search...")

    queries = _build_search_queries(profile)
    live_grants: list[dict] = []
    used_fallback = False

    # --- Live search ---
    try:
        raw_results = _run_tavily_searches(queries, emit)
        emit(
            AGENT_NAME,
            "thinking",
            f"Found {len(raw_results)} raw search results. Extracting grant data...",
        )
        live_grants = _extract_grants_from_search(raw_results, emit)
        emit(
            AGENT_NAME,
            "thinking",
            f"Extracted {len(live_grants)} distinct grants from live search.",
        )
    except Exception as e:
        emit(AGENT_NAME, "error", f"Live search pipeline failed: {e}. Switching to fallback.")
        live_grants = []

    # --- Fallback if needed ---
    if len(live_grants) < MIN_LIVE_RESULTS:
        emit(
            AGENT_NAME,
            "thinking",
            f"Live search returned {len(live_grants)} grants (need {MIN_LIVE_RESULTS}). "
            "Loading fallback grant list...",
        )
        try:
            fallback = _load_fallback_grants()
            # Merge: live first, then fallback (dedupe by name)
            existing_names = {g.get("name", "").lower() for g in live_grants}
            for g in fallback:
                if g.get("name", "").lower() not in existing_names:
                    live_grants.append(g)
            emit(AGENT_NAME, "thinking", f"Fallback loaded. Total candidates: {len(live_grants)}")
            used_fallback = True
        except Exception as e:
            emit(AGENT_NAME, "error", f"Failed to load fallback grants: {e}")
            raise RuntimeError("Both live search and fallback grant loading failed.") from e

    # --- Score and rank ---
    emit(
        AGENT_NAME,
        "thinking",
        f"Filtering expired and ineligible grants. Scoring remaining {len(live_grants)}...",
    )
    scored_grants = _score_grants(profile, live_grants, emit)

    if not scored_grants:
        emit(AGENT_NAME, "error", "No grants met the minimum fit score threshold.")
        return []

    source_note = " (includes fallback data)" if used_fallback else ""
    emit(
        AGENT_NAME,
        "done",
        f"Top {len(scored_grants)} matches identified{source_note} \u2713",
    )

    return scored_grants
