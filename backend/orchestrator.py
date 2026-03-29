"""
Orchestrator: runs the 4-agent pipeline and manages per-job SSE event queues.

Job lifecycle:
  1. main.py creates a queue via register_job(job_id) before starting the background task
  2. run_pipeline() runs agents sequentially, calling emit() after each step
  3. stream_events() reads from the queue and yields to the SSE endpoint
  4. A None sentinel signals the stream is finished
"""
import asyncio
import json
import uuid
from models import SSEEvent
from agents import agent1_parser, agent2_finder, agent3_readiness, agent4_writer

# In-memory store — sufficient for hackathon; replace with Redis for production
job_store: dict[str, asyncio.Queue] = {}


def create_job() -> str:
    job_id = str(uuid.uuid4())
    job_store[job_id] = asyncio.Queue()
    return job_id


async def _emit(job_id: str, event: SSEEvent) -> None:
    await job_store[job_id].put(event)


async def run_pipeline(job_id: str, user_text: str) -> None:
    async def emit(event: SSEEvent):
        await _emit(job_id, event)

    try:
        # Agent 1 — parse user text into structured profile
        profile = await agent1_parser.run(user_text, emit)

        # Agent 2 — find matching grants from database
        grants = await agent2_finder.run(profile, emit)

        if not grants:
            await emit(SSEEvent(
                agent="Grant Finder",
                status="error",
                message="No matching grants found for your profile.",
            ))
            return

        top_grant = grants[0]

        # Agent 3 — check readiness and eligibility
        readiness = await agent3_readiness.run(profile, top_grant, emit)

        # Agent 4 — draft the grant application
        await agent4_writer.run(profile, top_grant, readiness, emit)

    except Exception as e:
        # Emit the error over SSE so frontend gets a clean termination, never hangs
        agent_name = _infer_agent_from_error(e)
        await emit(SSEEvent(
            agent=agent_name,
            status="error",
            message=str(e),
        ))
    finally:
        # Sentinel — tells stream_events() to stop yielding
        await job_store[job_id].put(None)


async def stream_events(job_id: str):
    """
    Async generator. Yields SSE-formatted strings until the pipeline is done or times out.
    Cleans up the job from the store when finished.
    """
    queue = job_store.get(job_id)
    if queue is None:
        return

    try:
        while True:
            try:
                event = await asyncio.wait_for(queue.get(), timeout=120)
            except asyncio.TimeoutError:
                yield f"data: {json.dumps({'agent': 'pipeline', 'status': 'error', 'message': 'Pipeline timed out'})}\n\n"
                break

            if event is None:
                # Pipeline finished
                yield f"data: {json.dumps({'agent': 'pipeline', 'status': 'done'})}\n\n"
                break

            yield f"data: {event.model_dump_json()}\n\n"
    finally:
        job_store.pop(job_id, None)


def _infer_agent_from_error(e: Exception) -> str:
    msg = str(e).lower()
    if "agent 3" in msg or "readiness" in msg:
        return "Readiness Checker"
    if "agent 4" in msg or "writer" in msg:
        return "Grant Writer"
    if "agent 2" in msg or "finder" in msg:
        return "Grant Finder"
    if "agent 1" in msg or "parser" in msg:
        return "Profile Parser"
    return "pipeline"
