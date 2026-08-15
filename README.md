# GrantMatch.AI

> AI-powered hyper-local grant matching for nonprofits and startups — built at YHack 2026.

GrantMatch.AI takes a plain-English description of your organization and runs it through a 5-agent AI pipeline that finds real, location-specific grants, checks your eligibility, and drafts a complete grant application — all streamed live to the browser.

**Tracks:** Personal AI Agents · Societal Impact

---

## The Problem

Small nonprofits and early-stage startups leave millions in grant funding on the table every year — not because they're ineligible, but because finding the right grants and writing tailored applications is time-consuming and hard to navigate without dedicated staff or a grant writer.

GrantMatch.AI automates the entire discovery-to-draft pipeline in under two minutes.

---

## Demo

![Pipeline flow: form → 5 live agents → grant draft](https://i.imgur.com/placeholder.png)

> Local only. See [Running Locally](#running-locally) below.

---

## How It Works

GrantMatch.AI runs five AI agents in sequence. Each agent streams status updates to the frontend in real time via Server-Sent Events.

```
User describes their project
        │
        ▼
[Agent 1] Profile Parser        — extracts org type, location, mission, funding goal
        │                          (runs in parallel with Document Advisor)
        ├──▶ [Doc Advisor]       — generates a personalized document checklist
        │
        ▼
[Agent 2] Grant Finder          — live web search via Gemini + Google Search grounding;
        │                          scores every grant against your profile (0–100)
        ▼
[Agent 3] Readiness Checker     — deep eligibility analysis: hard blockers, soft blockers,
        │                          missing documents, readiness score
        ▼
[Agent 4] Grant Writer          — scrapes the grant page for application questions;
                                   falls back to standard questions if none found;
                                   drafts a full proposal section by section
```

### Models

| Agent | Model | Why |
|---|---|---|
| Profile Parser, Grant Finder, Grant Writer, Doc Advisor | Gemini 2.5 Flash | Fast extraction, live Google Search grounding, long-context prose writing |
| Readiness Checker | K2-Think-v2 (MBZUAI) | Reasoning model — better for structured eligibility analysis with blockers |

---

## Features

- **Natural language intake** — describe your org in a text box; no forms, no dropdowns
- **Live agent feed** — watch each agent think in real time via streaming SSE
- **Hyper-local grant search** — queries are built around your city, state, org type, and tags; falls back to 17 curated CT grants if live search returns too few results
- **Fit scoring** — every grant is scored 0–100 on location, org type, keyword overlap, funding range, and deadline validity
- **Document checklist** — personalized list of required and suggested docs, ranked by priority
- **Eligibility reassessment** — check off documents you already have and re-run Agent 3 to get an updated readiness score
- **Grant page scraping** — Agent 4 fetches the grant's URL and extracts the actual application questions before writing; falls back to standard questions if the page has none
- **Full proposal draft** — five sections (Project Summary, Problem Statement, Project Description, Community Impact, Use of Funds) written in the tone appropriate for the grant type
- **Saved grants dashboard** — all results are persisted to Supabase and viewable across sessions
- **Auth** — Supabase email/password authentication

---

## Tech Stack

| Layer | Technology |
|---|---|
| Frontend | React 19, Vite, Tailwind CSS, React Router, Lucide |
| Backend | Python 3.12, FastAPI, Server-Sent Events (SSE) |
| AI | Google Gemini 2.5 Flash, MBZUAI K2-Think-v2 |
| Database / Auth | Supabase (Postgres + Auth) |
| HTTP client | httpx (async) |

---

## Project Structure

```
GrantMatch.AI/
├── backend/
│   ├── main.py                  # FastAPI app, API routes
│   ├── orchestrator.py          # Pipeline runner, SSE queue management
│   ├── models.py                # Pydantic schemas (UserProfile, GrantObject, ...)
│   ├── llm.py                   # Shared LLM clients (Gemini + K2)
│   ├── supabase_client.py       # Supabase singleton
│   ├── smoke_test.py            # Unit + end-to-end smoke tests
│   ├── requirements.txt
│   ├── agents/
│   │   ├── agent1_parser.py     # Profile Parser (Gemini)
│   │   ├── agent2_finder.py     # Grant Finder (Gemini + Google Search)
│   │   ├── agent3_readiness.py  # Readiness Checker (K2-Think)
│   │   ├── agent4_writer.py     # Grant Writer (Gemini + web scraping)
│   │   └── agent_doc_checklist.py
│   └── data/
│       └── fallback_grants.json # 17 curated CT-focused grants
└── frontend/
    └── src/
        ├── App.jsx              # Main UI: form, live agent feed, results tabs
        ├── Dashboard.jsx        # Saved grants view
        ├── AuthPage.jsx         # Login / sign-up
        └── supabaseClient.js
```

---

## Running Locally

### Prerequisites

- Python 3.12+
- Node.js 18+
- A Supabase project
- API keys for Gemini and K2-Think

### 1. Clone

```bash
git clone https://github.com/brshin/yhack.git
cd yhack
```

### 2. Backend

```bash
cd backend
python -m venv venv
source venv/bin/activate      # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

Create `backend/.env`:

```env
GEMINI_API_KEY=your_gemini_api_key
K2_API_KEY=your_k2_api_key
SUPABASE_URL=https://your-project.supabase.co/
SUPABASE_SERVICE_ROLE_KEY=your_supabase_service_role_key
```

Start the server:

```bash
uvicorn main:app --reload
# Runs on http://localhost:8000
```

### 3. Frontend

```bash
cd frontend
npm install
npm run dev
# Runs on http://localhost:5173
```

Create `frontend/.env`:

```env
VITE_SUPABASE_URL=https://your-project.supabase.co/
VITE_SUPABASE_ANON_KEY=your_supabase_anon_key
```

### 4. Run the smoke tests

```bash
cd backend
source venv/bin/activate

# Unit tests (no server needed)
python smoke_test.py

# End-to-end test (server must be running)
python smoke_test.py --http
```

---

## API Reference

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/api/match` | Start the pipeline; returns `job_id` |
| `GET` | `/api/stream/{job_id}` | SSE stream of agent events and results |
| `POST` | `/api/jobs/{job_id}/reassess` | Re-run eligibility check with confirmed documents |
| `GET` | `/api/stream/{reassess_job_id}` | SSE stream for reassessment results |

### SSE Event Shape

```json
{
  "agent": "Grant Writer",
  "status": "thinking | done | section | error",
  "message": "Writing Problem Statement...",
  "section": "Problem Statement",
  "content": "## Problem Statement\n\n...",
  "result": null
}
```

---

## Team

| Name | Role |
|---|---|
| **Brandon** | Full Stack (primarily frontend) |
| **Aurial** | Database & Full Stack (primarily backend) |
| **Aadi** | Agents 1 & 2 — Profile Parser, Grant Finder |
| **Tenzin** | Agents 3 & 4 — Readiness Checker, Grant Writer |

---

## Acknowledgements

- [MBZUAI](https://mbzuai.ac.ae/) for the K2-Think-v2 reasoning model
- [Google Gemini](https://deepmind.google/technologies/gemini/) for 2.5 Flash with Google Search grounding
- [Supabase](https://supabase.com/) for auth and database
- YHack 2026 organizers and mentors
