# Agent Developer 1 — Context File
## Project: Hyper-Local Grant Matcher

You are building Agents 1 and 2 of a 4-agent pipeline for a hackathon project.
The product is a chat interface where a user describes their nonprofit/startup project
and the system finds matching grants, checks eligibility, and drafts the application.

---

## Repo Structure

```
yhack/
├── backend/
│   ├── main.py              ← FastAPI skeleton (already exists, do not break this)
│   ├── requirements.txt     ← Add your dependencies here
│   └── venv/                ← Virtual environment (already set up)
├── frontend/
└── AGENT_DEV1_CONTEXT.md    ← this file
```

You will be adding your agent code inside the `backend/` folder.
Suggested structure to create:

```
backend/
├── main.py                  ← already exists, backend dev owns this
├── requirements.txt         ← add anthropic, tavily-python here
├── agents/
│   ├── __init__.py
│   ├── profile_parser.py    ← Agent 1 (you build this)
│   └── grant_finder.py      ← Agent 2 (you build this)
└── data/
    └── fallback_grants.json ← static grant list for demo safety (you build this)
```

---

## Existing Backend (main.py)

The backend dev already has a FastAPI app with one route:
- `GET /` — health check
- `POST /api/chat` — receives `{ "message": str }`, currently echoes it back

The backend dev will replace the echo logic with calls to your agents.
Your job is to give them two importable Python functions:

```python
from agents.profile_parser import parse_profile
from agents.grant_finder import find_grants
```

These are the only two functions the backend needs from you.

---

## Full System Pipeline (for context)

```
User freeform text
        │
        ▼
  Agent 1: Profile Parser        ← YOU BUILD THIS
        │ outputs: dict (structured profile)
        ▼
  Agent 2: Grant Finder          ← YOU BUILD THIS
        │ outputs: list[dict] (ranked grants)
        ▼
  Agent 3: Readiness Checker     ← Agent Dev 2
        │ outputs: dict (eligibility + blockers)
        ▼
  Agent 4: Grant Writer          ← Agent Dev 2
        │ outputs: markdown string (streamed to frontend)
        ▼
  Frontend displays everything
```

The backend orchestrator calls agents in order and streams thought-process
messages to the frontend via SSE (Server-Sent Events).

---

## Agent 1: Profile Parser (`agents/profile_parser.py`)

### Function signature
```python
def parse_profile(user_text: str, emit) -> dict:
    """
    user_text: raw string from the user
    emit: callback function to send thought-process messages to the frontend
          call it like: emit("Profile Parser", "thinking", "Extracting project details...")
    returns: structured profile dict, or raises ValueError if required fields missing
    """
```

### Purpose
Turn freeform user text into a clean structured JSON profile.
Users give messy input — this agent normalizes it so every downstream agent
works from the same reliable data.

### Example Input
```
"I'm starting a community garden in New Haven, CT, nonprofit status pending,
budget around $5k, focused on food security for low-income families"
```

### Output schema
```json
{
  "project_name": "New Haven Community Garden",
  "org_type": "nonprofit",
  "org_stage": "pre-launch",
  "location": {
    "city": "New Haven",
    "state": "CT",
    "country": "US"
  },
  "mission": "Provide fresh produce and food education to low-income families",
  "industry_tags": ["urban agriculture", "food security", "community development"],
  "funding_goal": 5000,
  "funding_purpose": "equipment, seeds, land preparation",
  "demographics_served": ["low-income families", "children"],
  "certifications": [],
  "org_founding_date": null,
  "team_size": null,
  "missing_flags": [
    "EIN not mentioned",
    "501(c)(3) status not confirmed",
    "team size not provided"
  ]
}
```

### Rules
- `null` fields = user didn't mention it. Do NOT guess or hallucinate values.
- `missing_flags` = plain English list of absent fields. Agent 3 uses this.
- If `location`, `org_type`, or `mission` cannot be extracted → raise ValueError
  with a message listing what's missing so the frontend can ask the user to clarify.
- Prompt Claude to return valid JSON only (no extra prose around it).
- Parse and validate the JSON before returning — crash early if schema is wrong.

### Thought-process messages to emit
```
[Profile Parser] Extracting project details...
[Profile Parser] Identified: nonprofit, New Haven CT, food security focus ✓
[Profile Parser] Missing: EIN, 501(c)(3) status (flagged for later) ✓
```

### Claude prompt approach
```python
system_prompt = """
You are a structured data extractor. Given a freeform description of a project or organization,
extract the key details and return ONLY a valid JSON object with these exact fields:
project_name, org_type, org_stage, location (city/state/country), mission, industry_tags,
funding_goal (number or null), funding_purpose, demographics_served, certifications,
org_founding_date, team_size, missing_flags (list of fields that were not mentioned).

Return ONLY the JSON. No explanation. No markdown code blocks.
"""
```

---

## Agent 2: Grant Finder (`agents/grant_finder.py`)

### Function signature
```python
def find_grants(profile: dict, emit) -> list[dict]:
    """
    profile: structured dict from Agent 1
    emit: same callback as Agent 1
    returns: list of grant dicts sorted by fit_score descending, top 3-5 only
    """
```

### Purpose
Search grant databases, filter to what's actually relevant, and rank by fit score.

### Input
The full profile dict from Agent 1.

### Output schema (list of these objects)
```json
{
  "rank": 1,
  "name": "New Haven Community Foundation — Neighborhood Grants Program",
  "funder": "New Haven Community Foundation",
  "funder_type": "local_foundation",
  "amount_min": 2000,
  "amount_max": 10000,
  "deadline": "2025-06-01",
  "deadline_status": "open",
  "url": "https://...",
  "eligibility_summary": "Open to nonprofits in New Haven County",
  "requirements": [
    "501(c)(3) status or fiscal sponsor",
    "Project must serve New Haven residents",
    "One-page project summary required"
  ],
  "fit_score": 92,
  "fit_breakdown": {
    "location_match": true,
    "org_type_match": true,
    "keyword_overlap": ["food security", "community development"],
    "funding_range_match": true,
    "deadline_valid": true
  },
  "fit_reason": "Strong location match, nonprofit eligible, mission aligns with funder priorities"
}
```

### Ranking Logic (fit_score 0–100)
| Factor | Points |
|--------|--------|
| Location match (city or state) | 25 |
| org_type eligibility match | 25 |
| keyword overlap with industry_tags | 20 |
| funding range fits funding_goal | 15 |
| Deadline not expired | 15 |

Drop any grant with fit_score < 50. Drop expired deadlines. Return top 3–5 sorted desc.

### Search strategy
Use Tavily API. Build 2–3 targeted queries from the profile:
```python
queries = [
    f"{profile['location']['city']} {profile['location']['state']} nonprofit grant 2025 {profile['industry_tags'][0]}",
    f"Connecticut {profile['industry_tags'][1]} foundation funding {profile['org_type']}",
    f"local community grant {profile['location']['state']} {profile['org_type']} {profile['industry_tags'][0]}"
]
```
Use Claude to parse the raw search result text into the structured grant schema above.

### CRITICAL — Fallback Static Grant List
Live search WILL be slow during the demo. You MUST have a fallback.

Create `backend/data/fallback_grants.json` — a hardcoded list of 15–20 real,
relevant grants (CT-focused). If live search fails or returns < 3 results,
load this file and still run the ranking logic against it.

```python
import json, os

def load_fallback():
    path = os.path.join(os.path.dirname(__file__), "../data/fallback_grants.json")
    with open(path) as f:
        return json.load(f)
```

### Thought-process messages to emit
```
[Grant Finder] Searching Connecticut nonprofit grants...
[Grant Finder] Found 14 raw results. Filtering expired and ineligible...
[Grant Finder] Removed 9. Scoring remaining 5 by fit...
[Grant Finder] Top 3 matches identified ✓
```

---

## emit() callback contract (agree with backend dev)

The backend will pass you an `emit` function. Call it like this:

```python
emit("Profile Parser", "thinking", "Extracting project details...")
emit("Profile Parser", "done", "Profile extracted successfully")
emit("Grant Finder", "thinking", "Searching Connecticut grants...")
emit("Grant Finder", "done", "Top 3 matches identified")
emit("Grant Finder", "error", "Live search failed, using fallback data")
```

The backend turns these into SSE events and streams them to the frontend.

---

## What You Hand Off to Agent Dev 2

```python
# Agent 1 output — single dict
profile: dict

# Agent 2 output — list sorted by fit_score desc
grants: list[dict]
# Agent Dev 2 consumes grants[0] (rank 1) by default
```

### Fields Agent Dev 2 depends on (do NOT rename these)
| Field | Used by |
|-------|---------|
| `requirements` array | Agent 3 cross-references against profile |
| `funder_type` | Agent 4 uses to set writing tone |
| `fit_score` | Frontend displays on grant cards |
| `eligibility_summary` | Agent 3 uses as context |
| `missing_flags` (from profile) | Agent 3 uses for blockers checklist |

---

## Dependencies to Add to requirements.txt

```
anthropic
tavily-python
python-dotenv
```

---

## Environment Variables Needed (.env file in backend/)

```
ANTHROPIC_API_KEY=your_key_here
TAVILY_API_KEY=your_key_here
```

Get Tavily free API key at: tavily.com

---

## Stack
- Language: Python
- Framework: FastAPI (already set up)
- LLM: Claude API — model `claude-sonnet-4-6`
- Search: Tavily API
- No file I/O needed at runtime — pass data as dicts between agents
- For dev/testing: save test outputs as `profile.json` and `grants.json` locally

---

## Demo Flow You Enable

```
1. User types: "I'm starting a community garden in New Haven, nonprofit, ~$5k budget"
2. UI shows: [Profile Parser] Extracting project details... ✓
3. UI shows: [Grant Finder] Searching Connecticut grants... Found 3 ✓
4. UI shows: Grant cards appear with fit scores
5. Agent Dev 2's agents (3 and 4) take over from here
```
