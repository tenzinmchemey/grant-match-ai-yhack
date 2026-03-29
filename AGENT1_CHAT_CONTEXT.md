# Agent 1 + 2 — Chat Context Summary
## Sessions: March 28–29, 2026

---

## What Was Built

Full pipeline for Agents 1 and 2, plus a new Document Advisor agent, wired into the orchestrator with frontend support.

### Backend Files
| File | Purpose |
|------|---------|
| `backend/agents/agent1_parser.py` | Agent 1 — parses freeform user text into a structured profile dict |
| `backend/agents/agent2_finder.py` | Agent 2 — searches for grants via Gemini + Google Search grounding, scores by fit |
| `backend/agents/agent_doc_checklist.py` | Document Advisor — generates tailored required/suggested doc checklist from profile |
| `backend/agents/agent3_readiness.py` | Agent 3 (Tenzin) — eligibility checker, now accepts doc_checklist + confirmed_docs |
| `backend/agents/agent4_writer.py` | Agent 4 (Tenzin) — grant writer, streams sections |
| `backend/agents/__init__.py` | Exports `parse_profile`, `find_grants`, `build_doc_checklist` |
| `backend/data/fallback_grants.json` | 17 hardcoded CT-focused grants for demo safety |
| `backend/orchestrator.py` | Pipeline orchestrator — job queues, SSE streaming, job_results store, reassess support |
| `backend/main.py` | FastAPI app — `/api/match`, `/api/stream/{job_id}`, `/api/jobs/{job_id}/reassess` |
| `backend/models.py` | Pydantic models — UserProfile, GrantObject, ReadinessResult, SSEEvent, ReassessRequest |
| `backend/llm.py` | Shared LLM clients — `call_k2()` (Agent 3), `call_gemini()` (Agent 4) |
| `backend/smoke_test.py` | Direct + HTTP end-to-end tests for Agents 1, Doc Checklist, Agent 2, reassess |

### Frontend Files
| File | Purpose |
|------|---------|
| `frontend/src/App.jsx` | Full React UI — 4-tab layout, document checklist with checkboxes, reassess flow |

---

## API Stack

| Role | Service | Key Env Var |
|------|---------|-------------|
| Profile parsing + grant search | Google Gemini 2.5 Flash (`google-genai` SDK) | `GEMINI_API_KEY` |
| Eligibility checking (Agent 3) | K2-Think-v2 via `https://api.k2think.ai` | `K2_API_KEY` |
| Database persistence | Supabase (`grant_readiness` table) | `SUPABASE_URL`, `SUPABASE_KEY` |

**K2 notes:** Key starts with `IFM-`. Agent 3 uses it via raw httpx (in `llm.py`). K2 returns a `<think>...</think>` reasoning block before the answer — `call_k2()` strips it before returning.

---

## Full Pipeline Flow

```
POST /api/match { description, user_id }
        │
        ▼
  Orchestrator creates job_id, starts background task
        │
        ▼
  Agent 1 — parse_profile(user_text, emit) -> dict
        │  Gemini 2.5 Flash, strict JSON extraction
        │  Raises ValueError if location/org_type/mission missing
        ▼
  Document Advisor — build_doc_checklist(profile, emit) -> dict
        │  Gemini 2.5 Flash, generates required + suggested doc lists
        │  Ranked by importance, tailored to org type + industry
        │  Failure is non-blocking — pipeline continues
        ▼
  Agent 2 — find_grants(profile, emit) -> list[dict]
        │  Gemini + Google Search grounding (3 queries)
        │  Falls back to fallback_grants.json if < 3 live results
        │  Scores + ranks top 5 by fit score
        ▼
  Agent 3 — agent3_readiness.run(profile, grants, emit,
        │       doc_checklist=..., confirmed_docs=None)
        │  K2-Think-v2, checks eligibility per grant
        │  Cross-references required docs against confirmed_docs
        │  Missing rank 1-3 required docs → hard blockers
        ▼
  Agent 4 — agent4_writer.run(profile, top_grant, top_readiness, emit)
        │  Gemini 2.5 Flash, drafts 5 sections one at a time
        │  Each section emitted as SSEEvent(status="section")
        ▼
  _save_results(user_id, readiness_results, grants, draft)
        │  Saves to Supabase grant_readiness table
        ▼
  SSE stream closes (pipeline done sentinel)
```

---

## Document Advisor — `build_doc_checklist(profile, emit) -> dict`

Runs after Agent 1. Single Gemini call. Returns:

```json
{
  "org_summary": "Pre-launch nonprofit focused on food security in New Haven, CT",
  "required_documents": [
    { "name": "EIN documentation", "description": "...", "reason": "...", "rank": 1 },
    { "name": "IRS 501(c)(3) determination letter", "description": "...", "reason": "...", "rank": 2 }
  ],
  "suggested_documents": [
    { "name": "Board of Directors list", "description": "...", "reason": "...", "rank": 1 }
  ]
}
```

- `required_documents` — virtually all funders require these, tailored to org type + industry
- `suggested_documents` — some funders require these; not universal
- Industry-aware: solar startup gets different docs than food nonprofit
- Emitted to frontend as `SSEEvent(agent="Document Advisor", status="done", result=checklist)`

---

## Reassess Flow

User can check off documents they have in the frontend, then re-run Agent 3:

```
POST /api/jobs/{job_id}/reassess
Body: { "confirmed_documents": ["EIN documentation", "IRS 501(c)(3) letter", ...] }
Returns: { "reassess_job_id": "..." }

GET /api/stream/{reassess_job_id}
→ Re-runs Agent 3 only with updated confirmed_docs
→ Returns updated readiness scores + blockers
```

**Orchestrator stores job results** in `job_results[job_id]`:
- `profile_dict` — set after Agent 1
- `doc_checklist` — set after Document Advisor
- `grants_dicts` — set after Agent 2

These persist after the SSE stream is consumed so `/reassess` can use them.

---

## Agent 3 — Document Cross-Reference (updated)

`agent3_readiness.run()` now accepts:
```python
async def run(profile, grants, emit, doc_checklist=None, confirmed_docs=None)
```

When `doc_checklist` and `confirmed_docs` are provided, the prompt includes a cross-reference section:
- Missing required doc rank 1–3 → `hard_blocker`, -20 pts
- Missing required doc rank 4+ → `soft_blocker`, -10 pts
- Missing suggested doc (only if grant requires it) → `soft_blocker`, -5 pts

First pipeline run: `confirmed_docs=None` (user hasn't confirmed anything yet — soft blockers only).
Reassess run: `confirmed_docs=[list of names]` — precise cross-reference.

---

## emit() Callback Contract

All agents use the same 3-arg sync callback (Agents 1, 2, Doc Advisor):
```python
emit(agent_name: str, status: str, message: str)
# status: "thinking" | "done" | "error"
```

Agent 3 and 4 are async and use:
```python
await emit(SSEEvent(agent=..., status=..., message=..., result=..., section=..., content=...))
```

The orchestrator provides `_make_sync_emit()` to bridge sync agents into the async queue.

---

## Frontend — App.jsx

**4 tabs:**
1. **Matched Grants** — grant cards with fit score bar
2. **Document Checklist** — required (red) + suggested (amber) docs with checkboxes; Re-assess button
3. **Eligibility** — readiness score bars, hard/soft blockers, missing documents with link back to checklist
4. **Draft Proposal** — sections rendered as cards with clean headings

**Key state:**
- `jobId` — stored after `/api/match`, used for reassess call
- `docChecklist` — populated from `Document Advisor` SSE done event
- `confirmedDocs` — array of checked-off document names; persisted to `localStorage` keyed by `jobId`
- `pipelineError` — captures first error from SSE stream; shows banner with Retry button
- `draftSections` — `[{title, content}]` from Grant Writer section events

**Auto-tab switching:**
- Document Advisor done → switch to Documents tab
- Readiness Checker done → switch to Eligibility tab
- Grant Writer first section → switch to Draft tab

**Error recovery:**
- Any `status === "error"` SSE event captured into `pipelineError`
- Red banner in right panel shows agent name + message + Retry button
- Retry re-runs the full pipeline with same form data

**Profile completeness indicator:**
- 3 pills (Org type / Location / Mission) above submit button
- Turn green with checkmark as each required field is filled
- `X/3 required` counter; submit button disabled until all 3 complete

---

## Agent 2 Output Schema (fields Agent 3/4 depend on — do NOT rename)

| Field | Used by |
|-------|---------|
| `requirements` array | Agent 3 cross-references against profile |
| `funder_type` | Agent 4 sets writing tone |
| `fit_score` | Frontend displays on grant cards |
| `eligibility_summary` | Agent 3 uses as context |
| `missing_flags` (from profile) | Agent 3 uses for blockers checklist |

Orchestrator's `_normalize_grant()` maps Agent 2's field names to `GrantObject` schema:
- `organization` → `funder`
- `funder_type` → `grant_type`
- `link` → `url`
- `eligibility_summary` → `requirements`

---

## Supabase Integration (added in integration-2)

Pipeline saves results after Agent 4 completes:
```python
await _save_results(user_id, readiness_results, grants, draft)
```

Table: `grant_readiness` — one row per grant per run, with eligibility, scores, blockers, and draft (on top grant only).

`user_id` is threaded through from `POST /api/match { description, user_id }`.

---

## Smoke Test

```bash
# Direct agent tests — no server needed, just .env with GEMINI_API_KEY:
cd backend && python smoke_test.py

# Full HTTP end-to-end test — server must be running:
python smoke_test.py --http
```

Tests: Agent 1 (nonprofit CT + solar startup TX), Doc Checklist on both inputs (verifies industry differentiation), Agent 2, cross-field dependency check, ValueError on vague input, full HTTP pipeline + reassess endpoint.

---

## Known Issues / Notes

| Issue | Notes |
|-------|-------|
| `backend/venv/` broken | Created on Mac, won't run on Windows — recreate with Windows Python |
| Windows encoding | `✓` in emit messages can crash `cp1252` terminals — fine in FastAPI/SSE runtime |
| Grant search quality | Gemini Search grounding hits Google, not a real grants DB — fallback list covers demo |
| `job_results` memory | Grows unbounded — fine for hackathon, replace with Redis for production |
| K2 API key format | Starts with `IFM-` — uses `https://api.k2think.ai/v1/chat/completions` endpoint |

---

## Branch History

| Branch | What it contains |
|--------|-----------------|
| `Agent1-Checklist` | Agents 1 + 2 + Doc Advisor + frontend, standalone |
| `integration-2` | Full integrated pipeline with Supabase, all 4 agents wired |
| `optimized-agent` | Branched from `integration-2` — current working branch |
