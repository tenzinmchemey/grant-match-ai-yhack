from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from dotenv import load_dotenv
import httpx
import json
import os

import orchestrator
from models import MatchResponse, ReassessRequest, ReassessResponse

load_dotenv()

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Legacy model config (used by /api/chat and /api/gemini below) ─────────────

K2_API_URL = "https://api.k2think.ai/v1/chat/completions"
K2_API_KEY = os.getenv("K2_API_KEY")
K2_MODEL = "MBZUAI-IFM/K2-Think-v2"

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
GEMINI_MODEL = "gemini-2.5-flash"
GEMINI_API_URL = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent"


class UserRequest(BaseModel):
    message: str

# Frontend sends "description" and "user_id"
class MatchRequest(BaseModel):
    description: str
    user_id: str


# ── Health check ──────────────────────────────────────────────────────────────

@app.get("/")
def read_root():
    return {"status": "Backend is alive!"}


# ── Agent pipeline endpoints ──────────────────────────────────────────────────

@app.post("/api/match", response_model=MatchResponse)
async def start_pipeline(request: MatchRequest, background_tasks: BackgroundTasks):
    """
    Accepts user's project description, kicks off the 4-agent pipeline,
    and returns a job_id to connect to /api/stream/{job_id}.
    """
    job_id = orchestrator.create_job()
    background_tasks.add_task(orchestrator.run_pipeline, job_id, request.description, request.user_id)
    return MatchResponse(job_id=job_id)


@app.post("/api/jobs/{job_id}/reassess", response_model=ReassessResponse)
async def reassess_pipeline(job_id: str, request: ReassessRequest, background_tasks: BackgroundTasks):
    """
    Re-run Agent 3 (readiness check) for a completed pipeline job with an updated
    list of documents the user has confirmed they have. Connect to
    /api/stream/{reassess_job_id} for the SSE results stream.
    """
    if job_id not in orchestrator.job_results:
        raise HTTPException(status_code=404, detail="Job not found")
    if not orchestrator.job_results[job_id].get("grants_dicts"):
        raise HTTPException(status_code=409, detail="Pipeline has not completed yet")

    reassess_id = orchestrator.create_reassess_job()
    background_tasks.add_task(
        orchestrator.run_reassessment, reassess_id, job_id, request.confirmed_documents
    )
    return ReassessResponse(reassess_job_id=reassess_id)


@app.get("/api/stream/{job_id}")
async def stream_pipeline(job_id: str):
    """
    SSE stream for a running pipeline job. Connect immediately after /api/match.
    Emits agent thought logs and final results until pipeline is done.
    """
    if job_id not in orchestrator.job_store:
        raise HTTPException(status_code=404, detail="Job not found")

    return StreamingResponse(
        orchestrator.stream_events(job_id),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


# ── Legacy direct-model endpoints (kept for testing) ─────────────────────────

@app.post("/api/chat")
async def chat_with_agent(request: UserRequest):
    payload = {
        "model": K2_MODEL,
        "messages": [{"role": "user", "content": request.message}],
        "stream": False,
    }
    headers = {
        "Authorization": f"Bearer {K2_API_KEY}",
        "Content-Type": "application/json",
    }

    async with httpx.AsyncClient(timeout=60) as client:
        response = await client.post(K2_API_URL, json=payload, headers=headers)

    if response.status_code != 200:
        raise HTTPException(status_code=response.status_code, detail=response.text)

    data = response.json()
    reply = data["choices"][0]["message"]["content"]
    return {"reply": reply}


@app.post("/api/chat/stream")
async def chat_with_agent_stream(request: UserRequest):
    payload = {
        "model": K2_MODEL,
        "messages": [{"role": "user", "content": request.message}],
        "stream": True,
    }
    headers = {
        "Authorization": f"Bearer {K2_API_KEY}",
        "Content-Type": "application/json",
    }

    async def generate():
        async with httpx.AsyncClient(timeout=60) as client:
            async with client.stream("POST", K2_API_URL, json=payload, headers=headers) as response:
                async for line in response.aiter_lines():
                    if line.startswith("data: "):
                        chunk = line[6:]
                        if chunk == "[DONE]":
                            break
                        try:
                            data = json.loads(chunk)
                            delta = data["choices"][0]["delta"].get("content", "")
                            if delta:
                                yield f"data: {json.dumps({'delta': delta})}\n\n"
                        except (json.JSONDecodeError, KeyError):
                            continue

    return StreamingResponse(generate(), media_type="text/event-stream")


@app.post("/api/gemini")
async def chat_with_gemini(request: UserRequest):
    url = f"{GEMINI_API_URL}?key={GEMINI_API_KEY}"
    payload = {
        "contents": [{"parts": [{"text": request.message}]}]
    }

    async with httpx.AsyncClient(timeout=60) as client:
        response = await client.post(url, json=payload)

    if response.status_code != 200:
        raise HTTPException(status_code=response.status_code, detail=response.text)

    data = response.json()
    reply = data["candidates"][0]["content"]["parts"][0]["text"]
    return {"reply": reply}
