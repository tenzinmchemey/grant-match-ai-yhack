# Agent 1 + 2 — Chat Context Summary
## Session: March 28–29, 2026

---

## What Was Built

This branch contains Agents 1 and 2 of the Hyper-Local Grant Matcher pipeline.

### Files Created
| File | Purpose |
|------|---------|
| `backend/agents/profile_parser.py` | Agent 1 — parses freeform user text into a structured profile dict |
| `backend/agents/grant_finder.py` | Agent 2 — searches for grants and scores them by fit |
| `backend/agents/__init__.py` | Exports `parse_profile` and `find_grants` |
| `backend/data/fallback_grants.json` | 17 hardcoded CT-focused grants for demo safety |
| `backend/.env.example` | Template for required API keys |

### Files Removed
- `backend/main.py` — deleted from this branch at user request (backend dev owns it on main)

---

## API Stack

| Role | Service | Key Env Var |
|------|---------|-------------|
| LLM + Search | Google Gemini 2.5 Flash | `GEMINI_API_KEY` |
| Unused (reserved) | Kimi K2 (Moonshot AI) | `K2_API_KEY` |

**Note on K2:** `K2_API_KEY` starts with `IFM-`. Research confirmed Kimi K2 uses the OpenAI-compatible SDK:
```python
from openai import OpenAI
client = OpenAI(api_key=K2_API_KEY, base_url="https://api.moonshot.ai/v1")
# model: "kimi-k2-0905-preview" or "kimi-k2-thinking"
```
K2 is not yet wired into the agents — Gemini handles everything currently.

---

## How the Agents Work

### Agent 1 — `parse_profile(user_text, emit) -> dict`
1. Sends user text to Gemini with a strict JSON extraction prompt
2. Validates that `location`, `org_type`, and `mission` are present
3. Raises `ValueError` if required fields are missing
4. Returns structured profile dict

**Output schema:**
```json
{
  "project_name": "...",
  "org_type": "nonprofit",
  "org_stage": "pre-launch",
  "location": { "city": "New Haven", "state": "CT", "country": "US" },
  "mission": "...",
  "industry_tags": ["food security", "urban agriculture"],
  "funding_goal": 5000,
  "funding_purpose": null,
  "demographics_served": ["low-income families"],
  "certifications": [],
  "org_founding_date": null,
  "team_size": null,
  "missing_flags": ["EIN not mentioned", "501(c)(3) status not confirmed"]
}
```

### Agent 2 — `find_grants(profile, emit) -> list[dict]`
1. Builds 3 targeted search queries from the profile (location + org type + tags)
2. Calls Gemini with Google Search grounding — Gemini browses the web in real time
3. Extracts structured grant objects from the search text (second Gemini call)
4. Falls back to `fallback_grants.json` if < 3 live results
5. Scores all grants against the profile via a third Gemini call (rubric below)
6. Returns top 5 sorted by fit score descending

**Fit score rubric (0–100):**
| Factor | Points |
|--------|--------|
| Location match (city or state) | 25 |
| Org type eligibility | 25 |
| Keyword overlap with industry_tags | 20 |
| Funding range fits funding_goal | 15 |
| Deadline not expired | 15 |

**Output schema (each grant):**
```json
{
  "rank": 1,
  "name": "...",
  "organization": "...",
  "funder_type": "local_foundation",
  "amount_min": 2000,
  "amount_max": 10000,
  "deadline": "2025-09-01",
  "deadline_status": "open",
  "link": "https://...",
  "eligibility_summary": "...",
  "requirements": ["501(c)(3) required", "..."],
  "fit_score": 87,
  "fit_breakdown": {
    "location_match": true,
    "org_type_match": true,
    "keyword_overlap": ["food security", "community development"],
    "funding_range_match": true,
    "deadline_valid": true
  },
  "fit_reason": "Strong CT location match, nonprofit eligible, food security aligns with funder priorities",
  "reasoning": "..."
}
```

---

## emit() Callback Contract

Both agents use the same 3-arg callback:
```python
emit(agent_name: str, status: str, message: str)
# status: "thinking" | "done" | "error"

# Examples:
emit("Profile Parser", "thinking", "Extracting project details...")
emit("Profile Parser", "done", "Profile extracted successfully ✓")
emit("Grant Finder", "thinking", "Searching (1/3): New Haven CT nonprofit grant 2025...")
emit("Grant Finder", "done", "Top 5 matches identified ✓")
emit("Grant Finder", "error", "Live search failed, using fallback data")
```

---

## How to Import (for backend dev)

```python
from agents.profile_parser import parse_profile
from agents.grant_finder import find_grants
```

---

## Fields Agent Dev 2 Depends On (do NOT rename)

| Field | Used by |
|-------|---------|
| `requirements` array (on each grant) | Agent 3 cross-references against profile |
| `funder_type` | Agent 4 sets writing tone |
| `fit_score` | Frontend displays on grant cards |
| `eligibility_summary` | Agent 3 uses as context |
| `missing_flags` (from profile) | Agent 3 uses for blockers checklist |

---

## Setup

1. Copy `backend/.env.example` → `backend/.env` and fill in keys
2. Install dependencies (use system Python 3.14, NOT the Mac venv):
   ```
   pip install google-genai python-dotenv fastapi uvicorn
   ```
3. Run backend:
   ```
   uvicorn main:app --reload
   ```

---

## Known Issues / TODOs

| Issue | Notes |
|-------|-------|
| Broken venv | `backend/venv/` was created on Mac, won't run on Windows — recreate with Windows Python |
| `main.py` deleted from this branch | Backend dev needs to re-add and wire in `parse_profile` + `find_grants` |
| K2 API unused | Kimi K2 key is in `.env` but not wired into any agent yet |
| Windows encoding | `✓` in emit messages can crash `cp1252` terminals — fine in FastAPI/SSE runtime |
| Grant search quality | Gemini Search grounding hits Google, not a real grants DB — fallback list covers demo |

---

## Smoke Test Result (verified working)

```
=== AGENT 1 ===
[Profile Parser] [thinking] Starting profile extraction...
[Profile Parser] [thinking] Identified: nonprofit, New Haven, CT, community development focus ✓
[Profile Parser] [done] Profile extracted successfully ✓

=== AGENT 2 ===
[Grant Finder] [thinking] Searching (1/3): New Haven CT nonprofit grant 2025 community development
[Grant Finder] [thinking] Extracted 23 distinct grants from live search.
[Grant Finder] [thinking] Scoring 23 grants against your profile...
[Grant Finder] [done] Top 5 matches identified ✓

Results:
  [87] Small Grants Program — Community Foundation for Greater New Haven
  [87] Emerging Grant Program — New Alliance Foundation
  [87] Ralph J. Torraco Food Bank/Shelter Fund Grant — UNICO Foundation
  [87] Eversource Energy Foundation Grant Opportunities
  [87] Community Grants — American Savings Foundation
```
