"""
Agent 1: Profile Parser
Owner: Aadi

Replace the body of run() with real LLM parsing logic.
DO NOT change the function signature — orchestrator.py depends on it.

Input:  raw freeform user text
Output: UserProfile
"""
from typing import Callable
from models import UserProfile, SSEEvent


async def run(user_text: str, emit: Callable) -> UserProfile:
    # TODO (Aadi): replace stub body with real parsing logic using call_gemini or call_k2

    await emit(SSEEvent(agent="Profile Parser", status="thinking", message="Extracting project details..."))
    await emit(SSEEvent(agent="Profile Parser", status="thinking", message="Identified: nonprofit, New Haven CT, food security focus ✓"))
    await emit(SSEEvent(agent="Profile Parser", status="thinking", message="Missing: EIN, team size (flagged for Readiness Agent)"))

    # Stub data — realistic mock so downstream agents run end-to-end
    profile = UserProfile(
        project_name="Community Garden",
        org_type="nonprofit",
        org_stage="pre-launch",
        location={"city": "New Haven", "state": "CT", "country": "US"},
        mission="food security for low-income families",
        industry_tags=["urban agriculture", "food access", "community development"],
        funding_goal=5000,
        certifications=[],
        missing_flags=["EIN not mentioned", "no team size given"],
    )

    await emit(SSEEvent(agent="Profile Parser", status="done", result=profile.model_dump()))
    return profile
