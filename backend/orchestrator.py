"""
Orchestrator: runs the 4-agent pipeline and manages per-job SSE event queues.

Job lifecycle:
  1. main.py creates a queue via create_job() before starting the background task
  2. run_pipeline() runs agents sequentially, calling emit() after each step
  3. stream_events() reads from the queue and yields to the SSE endpoint
  4. A None sentinel signals the stream is finished
"""
import asyncio
import json
import uuid
from models import SSEEvent, UserProfile, GrantObject
from agents.agent1_parser import parse_profile
from agents.agent2_finder import find_grants
from agents.agent_doc_checklist import build_doc_checklist
from agents import agent3_readiness, agent4_writer
from supabase_client import get_supabase

# In-memory stores — sufficient for hackathon; replace with Redis for production
job_store: dict[str, asyncio.Queue] = {}

# Persists pipeline results after the SSE stream is consumed so /reassess can use them
job_results: dict[str, dict] = {}
# { job_id: { "profile_dict": dict, "grants_dicts": list, "doc_checklist": dict | None } }


def create_job() -> str:
    job_id = str(uuid.uuid4())
    job_store[job_id] = asyncio.Queue()
    job_results[job_id] = {"profile_dict": None, "grants_dicts": None, "doc_checklist": None, "user_id": None}
    return job_id


def create_reassess_job() -> str:
    """Create a new SSE queue for a re-assessment run. Returns the new reassess_job_id."""
    reassess_id = str(uuid.uuid4())
    job_store[reassess_id] = asyncio.Queue()
    return reassess_id


async def _emit(job_id: str, event: SSEEvent) -> None:
    await job_store[job_id].put(event)


def _make_sync_emit(job_id: str, loop: asyncio.AbstractEventLoop):
    """
    Returns a synchronous emit adapter for Aadi's agents (agents 1 & 2).

    Aadi's agents call emit(agent_name, status, message) with 3 positional args.
    Our SSE system expects emit(SSEEvent). This adapter bridges the two.
    asyncio.run_coroutine_threadsafe is used because Aadi's agents run in a
    thread (via asyncio.to_thread) and cannot directly await coroutines.
    """
    def sync_emit(agent_name: str, status: str, message: str):
        event = SSEEvent(agent=agent_name, status=status, message=message)
        asyncio.run_coroutine_threadsafe(
            job_store[job_id].put(event), loop
        )
    return sync_emit


def _normalize_grant(raw: dict) -> dict:
    """
    Translate Aadi's grant dict field names to our GrantObject schema.

    Aadi's schema        → Our GrantObject schema
    organization         → funder
    funder_type          → grant_type
    link                 → url
    eligibility_summary  → requirements
    reasoning            → fit_reason (fallback)
    """
    return {
        "id": _slugify(raw.get("name", "unknown")),
        "name": raw.get("name", "Unknown Grant"),
        "funder": raw.get("organization") or raw.get("funder", "Unknown"),
        "amount_min": _safe_int(raw.get("amount_min")),
        "amount_max": _safe_int(raw.get("amount_max")),
        "amount_text": _format_amount(raw.get("amount_min"), raw.get("amount_max")),
        "deadline": raw.get("deadline"),
        "url": raw.get("link") or raw.get("url", ""),
        "grant_type": _normalize_grant_type(raw.get("funder_type") or raw.get("grant_type") or "other"),
        "org_types": raw.get("org_types") or [],
        "industry_tags": raw.get("industry_tags") or [],
        "eligible_states": raw.get("eligible_states") or [],
        "eligible_cities": raw.get("eligible_cities") or [],
        "requirements": raw.get("eligibility_summary") or (
            ", ".join(raw.get("requirements")) if isinstance(raw.get("requirements"), list) else raw.get("requirements") or ""
        ),
        "required_documents": raw.get("requirements") if isinstance(raw.get("requirements"), list) else [],
        "c501c3_required": raw.get("c501c3_required"),
        "ein_required": raw.get("ein_required"),
        "status": "active" if raw.get("deadline_status") != "closed" else "inactive",
        "fit_score": int(raw.get("fit_score") or 0),
        "fit_reason": raw.get("fit_reason") or raw.get("reasoning", ""),
    }


def _normalize_profile(raw: dict) -> dict:
    """
    Aadi's profile has extra fields (funding_purpose, demographics_served, etc.)
    and slightly different org_stage values. Map to our UserProfile schema.
    """
    org_stage_map = {
        "idea": "pre-launch",
        "pre-launch": "pre-launch",
        "early-stage": "early",
        "established": "established",
    }
    return {
        "project_name": raw.get("project_name") or "Unnamed Project",
        "org_type": raw.get("org_type") or "nonprofit",
        "org_stage": org_stage_map.get(raw.get("org_stage") or "", (raw.get("org_stage") or "pre-launch")),
        "location": raw.get("location") or {},
        "mission": raw.get("mission") or "",
        "industry_tags": raw.get("industry_tags") or [],
        "funding_goal": _safe_float(raw.get("funding_goal")),
        "certifications": raw.get("certifications") or [],
        "missing_flags": raw.get("missing_flags") or [],
    }


def _slugify(name: str) -> str:
    return name.lower().replace(" ", "-").replace("/", "-")[:50]


def _safe_int(val) -> int:
    if not val:
        return 0
    try:
        return int(str(val).replace("$", "").replace(",", "").strip())
    except (ValueError, TypeError):
        return 0


def _safe_float(val) -> float:
    if not val:
        return 0.0
    try:
        return float(str(val).replace("$", "").replace(",", "").strip())
    except (ValueError, TypeError):
        return 0.0


def _format_amount(mn, mx) -> str:
    try:
        mn = _safe_int(mn) or None
        mx = _safe_int(mx) or None
    except Exception:
        mn = mx = None
    if mn and mx:
        return f"${mn:,}–${mx:,}"
    if mx:
        return f"Up to ${mx:,}"
    if mn:
        return f"From ${mn:,}"
    return "Amount not specified"


def _normalize_grant_type(raw) -> str:
    if not raw:
        return "local_foundation"
    mapping = {
        "local_foundation": "local_foundation",
        "state_foundation": "state",
        "national_foundation": "local_foundation",
        "federal_government": "federal",
        "state_government": "state",
        "corporate": "corporate",
        "regional_foundation": "local_foundation",
    }
    return mapping.get(str(raw).lower(), "local_foundation")


async def _save_results(user_id: str, readiness_results, grants, application_result: dict | None) -> None:
    """
    Save each readiness result as its own row. The application questions from Agent 4
    are serialized into the draft column on the top grant's row (grants[0]).
    """
    # Serialize questions into the draft column so no schema change is needed
    draft_text = None
    if application_result:
        qa_pairs = application_result.get("qa_pairs") or []
        source = application_result.get("questions_source", "generic")
        source_label = "Scraped from grant page" if source == "scraped" else "Standard application questions"
        if qa_pairs:
            lines = [f"APPLICATION Q&A ({source_label})\n"]
            for i, pair in enumerate(qa_pairs):
                lines.append(f"Q{i + 1}: {pair.get('question', '')}")
                lines.append(f"A{i + 1}: {pair.get('answer', '')}\n")
            draft_text = "\n".join(lines)

    try:
        db = get_supabase()
        rows = []
        for i, (result, grant) in enumerate(zip(readiness_results, grants)):
            rows.append({
                "user_id": user_id,
                "grant_name": result.grant,
                "grant_funder": grant.funder,
                "grant_amount_text": grant.amount_text,
                "eligibility": result.eligibility,
                "readiness_score": result.readiness_score,
                "hard_blockers": result.hard_blockers,
                "soft_blockers": result.soft_blockers,
                "missing_documents": result.missing_documents,
                "verdict": result.verdict,
                "draft": draft_text if i == 0 else None,
            })
        if rows:
            print(f"[Supabase] Saving {len(rows)} rows for user {user_id}")
            response = db.table("grant_readiness").insert(rows).execute()
            print(f"[Supabase] Save response: {response}")
    except Exception as e:
        import traceback
        print(f"[Supabase] Failed to save results: {e}")
        traceback.print_exc()


async def run_pipeline(job_id: str, user_text: str, user_id: str) -> None:
    """
    Phase 1: Profile Parser → Document Advisor → PAUSE.
    The pipeline stops after building the document checklist so the user can
    confirm which documents they have. Phase 2 (grant search + eligibility +
    writer) starts when the user clicks Continue, calling /api/jobs/{job_id}/reassess.
    """
    loop = asyncio.get_running_loop()
    sync_emit = _make_sync_emit(job_id, loop)
    job_results[job_id]["user_id"] = user_id

    async def emit(event: SSEEvent):
        await _emit(job_id, event)

    try:
        # Agent 1 — parse user text into structured profile
        profile_dict = await asyncio.to_thread(parse_profile, user_text, sync_emit)
        job_results[job_id]["profile_dict"] = profile_dict

        # Document Advisor — build personalised checklist from the profile
        try:
            doc_checklist = await asyncio.to_thread(build_doc_checklist, profile_dict, sync_emit)
            job_results[job_id]["doc_checklist"] = doc_checklist
            await emit(SSEEvent(
                agent="Document Advisor",
                status="done",
                message="Document checklist ready",
                result=doc_checklist,
            ))
        except Exception as e:
            await emit(SSEEvent(
                agent="Document Advisor",
                status="error",
                message=f"Could not generate document checklist: {e}",
            ))
            job_results[job_id]["doc_checklist"] = None

        # Pause — user confirms documents before we search for grants
        await emit(SSEEvent(
            agent="pipeline",
            status="paused",
            message="Profile parsed! Check off the documents you have, then click Continue to search for grants and check eligibility.",
        ))

    except Exception as e:
        agent_name = _infer_agent_from_error(e)
        await emit(SSEEvent(
            agent=agent_name,
            status="error",
            message=str(e),
        ))
    finally:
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
                event = await asyncio.wait_for(queue.get(), timeout=180)
            except asyncio.TimeoutError:
                yield f"data: {json.dumps({'agent': 'pipeline', 'status': 'error', 'message': 'Pipeline timed out'})}\n\n"
                break

            if event is None:
                yield f"data: {json.dumps({'agent': 'pipeline', 'status': 'done'})}\n\n"
                break

            yield f"data: {event.model_dump_json()}\n\n"
    finally:
        job_store.pop(job_id, None)


async def run_reassessment(reassess_id: str, original_job_id: str, confirmed_docs: list[str]) -> None:
    """
    Phase 2: Grant Finder → Readiness Checker → Grant Writer.
    Uses the stored profile and checklist from Phase 1, plus the user's confirmed
    documents. Runs the full remaining pipeline and streams results via reassess_id.
    """
    loop = asyncio.get_running_loop()
    sync_emit = _make_sync_emit(reassess_id, loop)

    async def emit(event: SSEEvent):
        await _emit(reassess_id, event)

    results = job_results.get(original_job_id)
    if not results or not results.get("profile_dict"):
        await emit(SSEEvent(
            agent="Grant Finder",
            status="error",
            message="Original pipeline results not found. Please re-run the full pipeline.",
        ))
        await job_store[reassess_id].put(None)
        return

    profile_dict = results["profile_dict"]
    profile = UserProfile(**_normalize_profile(profile_dict))
    doc_checklist = results.get("doc_checklist")
    user_id = results.get("user_id", "")

    try:
        # Agent 2 — find matching grants (now that we know what docs the user has)
        grants_dicts = await asyncio.to_thread(find_grants, profile_dict, sync_emit)
        grants = [GrantObject(**_normalize_grant(g)) for g in grants_dicts]

        if not grants:
            await emit(SSEEvent(
                agent="Grant Finder",
                status="error",
                message="No matching grants found for your profile.",
            ))
            return

        # Emit grants to frontend so the Matched Grants tab populates
        await emit(SSEEvent(
            agent="Grant Finder",
            status="done",
            message=f"Found {len(grants)} matching grant(s)",
            result=[g.model_dump() for g in grants],
        ))

        # Agent 3 — eligibility check with user's confirmed documents
        readiness_results = await agent3_readiness.run(
            profile, grants, emit, doc_checklist=doc_checklist, confirmed_docs=confirmed_docs
        )

        if not readiness_results:
            await emit(SSEEvent(
                agent="Readiness Checker",
                status="error",
                message="Could not determine eligibility for any grants.",
            ))
            return

        # Agent 4 — draft application for the top grant
        top_grant = grants[0]
        top_readiness = readiness_results[0]
        draft = await agent4_writer.run(profile, top_grant, top_readiness, emit)

        # Save to Supabase
        if user_id:
            await _save_results(user_id, readiness_results, grants, draft)

    except Exception as e:
        await emit(SSEEvent(
            agent="pipeline",
            status="error",
            message=str(e),
        ))
    finally:
        await job_store[reassess_id].put(None)


def _infer_agent_from_error(e: Exception) -> str:
    msg = str(e).lower()
    if "readiness" in msg:
        return "Readiness Checker"
    if "writer" in msg or "grant writer" in msg:
        return "Grant Writer"
    if "grant finder" in msg or "find_grants" in msg:
        return "Grant Finder"
    if "profile" in msg or "parse_profile" in msg:
        return "Profile Parser"
    return "pipeline"
