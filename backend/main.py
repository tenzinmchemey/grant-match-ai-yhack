import asyncio
import json
import uuid
from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

app = FastAPI()

# Allow your React frontend to talk to this API
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class MatchRequest(BaseModel):
    description: str

@app.post("/api/match")
async def start_match_job(request: MatchRequest):
    print(f"Received project description: {request.description}")
    job_id = str(uuid.uuid4())
    return {"job_id": job_id}

@app.get("/api/stream/{job_id}")
async def stream_agent_workflow(job_id: str):
    
    # HELPER: Safely formats the dictionary into an SSE string without f-string backslash errors
    def make_event(data_dict):
        return f"data: {json.dumps(data_dict)}\n\n"

    async def event_generator():
        # --- AGENT 1: Profile Parser ---
        yield make_event({'agent': 'Profile Parser', 'status': 'thinking', 'message': 'Extracting project details from input...'})
        await asyncio.sleep(1.5)
        yield make_event({'agent': 'Profile Parser', 'status': 'done', 'message': 'Identified: nonprofit, New Haven CT, food security focus'})
        await asyncio.sleep(0.5)

        # --- AGENT 2: Grant Finder ---
        yield make_event({'agent': 'Grant Finder', 'status': 'thinking', 'message': 'Searching Connecticut nonprofit grants...'})
        await asyncio.sleep(2)
        yield make_event({'agent': 'Grant Finder', 'status': 'thinking', 'message': 'Found 14 raw results. Filtering expired and ineligible...'})
        await asyncio.sleep(1.5)
        
        mock_grants = [
            {
                "name": "New Haven Community Foundation - Neighborhood Grants",
                "funder": "New Haven Community Foundation",
                "amount": "$2,000–$10,000",
                "deadline": "2026-06-01",
                "type": "local foundation",
                "fit_score": 92,
                "fit_reason": "Location match, nonprofit eligible, food security aligns with funder priorities."
            },
            {
                "name": "CT Urban Agriculture Micro-Grant",
                "funder": "CT Department of Agriculture",
                "amount": "$5,000",
                "deadline": "2026-05-15",
                "type": "state government",
                "fit_score": 85,
                "fit_reason": "Perfect match for community gardens and food access initiatives in urban areas."
            }
        ]
        yield make_event({'agent': 'Grant Finder', 'status': 'done', 'message': 'Top matches identified.', 'result': mock_grants})
        await asyncio.sleep(1)

        # --- AGENT 3: Readiness Checker ---
        yield make_event({'agent': 'Readiness Checker', 'status': 'thinking', 'message': 'Reviewing eligibility against profile...'})
        await asyncio.sleep(2)
        
        mock_readiness = {
            "grant": "New Haven Community Foundation - Neighborhood Grants",
            "eligibility": "likely_eligible",
            "readiness_score": 68,
            "blockers": [
                "Nonprofit status is pending — most foundations require 501(c)(3) determination letter.",
                "No EIN on file — required for all grant applications."
            ],
            "verdict": "You can begin drafting now, but cannot submit until 501(c)(3) is finalized."
        }
        yield make_event({'agent': 'Readiness Checker', 'status': 'done', 'message': 'Eligibility check complete.', 'result': mock_readiness})
        await asyncio.sleep(1.5)

        # --- AGENT 4: Grant Writer ---
        yield make_event({'agent': 'Grant Writer', 'status': 'thinking', 'message': 'Drafting for New Haven Community Foundation...'})
        await asyncio.sleep(1)
        
        yield make_event({'agent': 'Grant Writer', 'status': 'thinking', 'message': 'Writing Project Summary...'})
        await asyncio.sleep(1.5)
        yield make_event({'agent': 'Grant Writer', 'status': 'done', 'result': '**Project Summary:**\nWe are proposing the establishment of a community garden in New Haven, CT, aimed at combatting food insecurity for low-income families. This initiative will provide fresh produce directly to the community while serving as an educational hub for urban agriculture.'})
        
        yield make_event({'agent': 'Grant Writer', 'status': 'thinking', 'message': 'Writing Problem Statement...'})
        await asyncio.sleep(2)
        yield make_event({'agent': 'Grant Writer', 'status': 'done', 'result': '**Problem Statement:**\nNew Haven faces significant challenges with food deserts, where low-income residents lack access to affordable, nutritious food. Relying on processed foods leads to long-term health disparities. A local, community-run garden directly intervenes in this cycle.'})
        
        yield make_event({'agent': 'Grant Writer', 'status': 'thinking', 'message': 'Writing Budget Justification...'})
        await asyncio.sleep(1.5)
        yield make_event({'agent': 'Grant Writer', 'status': 'done', 'result': '**Budget Justification:**\nThe requested $5,000 will be strictly allocated to foundational materials: raised bed lumber ($1,200), organic soil and compost ($1,500), seeds/starts ($300), water irrigation setup ($1,000), and community outreach materials ($1,000).'})
        
        yield make_event({'agent': 'Grant Writer', 'status': 'done', 'message': 'Draft complete.'})

    return StreamingResponse(event_generator(), media_type="text/event-stream")