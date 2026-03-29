from __future__ import annotations
from pydantic import BaseModel


# ── Inter-agent data shapes ───────────────────────────────────────────────────

class UserProfile(BaseModel):
    project_name: str
    org_type: str                    # "nonprofit" | "startup" | "small_business"
    org_stage: str                   # "pre-launch" | "early" | "established"
    location: dict                   # {"city": str, "state": str, "country": str}
    mission: str
    industry_tags: list[str]
    funding_goal: float
    certifications: list[str]
    missing_flags: list[str]         # e.g. ["EIN not mentioned", "no team size given"]


class GrantObject(BaseModel):
    id: str
    name: str
    funder: str
    amount_min: int
    amount_max: int
    amount_text: str                 # human-readable e.g. "$2,000–$10,000"
    deadline: str | None = None      # "YYYY-MM-DD"
    url: str | None = None
    grant_type: str                  # "local_foundation" | "federal" | "state" | "corporate"
    org_types: list[str]
    industry_tags: list[str]
    eligible_states: list[str]
    eligible_cities: list[str]
    requirements: str
    required_documents: list[str]
    c501c3_required: bool | None = None
    ein_required: bool | None = None
    status: str                      # "active" | "inactive"
    fit_score: int                   # 0–100
    fit_reason: str


class ReadinessResult(BaseModel):
    grant: str
    eligibility: str                 # "likely_eligible" | "maybe" | "not_eligible"
    readiness_score: int             # 0–100
    hard_blockers: list[str]
    soft_blockers: list[str]
    missing_documents: list[str]
    missing_profile_fields: list[str]
    verdict: str                     # plain-English user-facing sentence


# ── SSE event shape ───────────────────────────────────────────────────────────

class SSEEvent(BaseModel):
    agent: str
    status: str                      # "thinking" | "done" | "section" | "error"
    message: str | None = None
    result: dict | list | str | None = None
    section: str | None = None
    content: str | None = None


# ── API layer ─────────────────────────────────────────────────────────────────

class MatchRequest(BaseModel):
    description: str
    user_id: str

class MatchResponse(BaseModel):
    job_id: str

class ReassessRequest(BaseModel):
    confirmed_documents: list[str]   # names of documents user confirmed they have

class ReassessResponse(BaseModel):
    reassess_job_id: str             # connect to /api/stream/{reassess_job_id} for results
