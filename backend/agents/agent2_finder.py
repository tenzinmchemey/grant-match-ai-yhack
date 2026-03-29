"""
Agent 2: Grant Finder
Owner: Aadi

Replace the body of run() with real Supabase query + ranking logic.
DO NOT change the function signature — orchestrator.py depends on it.

Input:  UserProfile
Output: list[GrantObject] ranked by fit_score descending (top 10 max)
"""
from typing import Callable
from models import UserProfile, GrantObject, SSEEvent


async def run(profile: UserProfile, emit: Callable) -> list[GrantObject]:
    # TODO (Aadi): replace stub body with real Supabase query + scoring logic

    await emit(SSEEvent(agent="Grant Finder", status="thinking", message="Querying internal grants database..."))
    await emit(SSEEvent(agent="Grant Finder", status="thinking", message="Found 14 candidate grants. Filtering expired and ineligible..."))
    await emit(SSEEvent(agent="Grant Finder", status="thinking", message="Removed 9. Scoring remaining 5 by fit..."))
    await emit(SSEEvent(agent="Grant Finder", status="thinking", message="Top 3 matches identified ✓"))

    # Stub data — realistic mock grants so Agents 3 & 4 run end-to-end
    grants = [
        GrantObject(
            id="nhcf-neighborhood-001",
            name="New Haven Community Foundation - Neighborhood Grants",
            funder="New Haven Community Foundation",
            amount_min=2000,
            amount_max=10000,
            amount_text="$2,000–$10,000",
            deadline="2025-09-01",
            url="https://nhcf.org/grants/neighborhood",
            grant_type="local_foundation",
            org_types=["nonprofit"],
            industry_tags=["community development", "food access", "urban agriculture"],
            eligible_states=["CT"],
            eligible_cities=["New Haven"],
            requirements="Must serve New Haven residents. Nonprofit or fiscally sponsored project.",
            required_documents=["501(c)(3) letter", "EIN", "board member list", "project budget"],
            c501c3_required=True,
            ein_required=True,
            status="active",
            fit_score=92,
            fit_reason="Location match, nonprofit eligible, food security aligns with funder priorities",
        ),
        GrantObject(
            id="ct-dept-ag-002",
            name="Connecticut Dept of Agriculture - Community Farm Grant",
            funder="CT Department of Agriculture",
            amount_min=5000,
            amount_max=25000,
            amount_text="$5,000–$25,000",
            deadline="2025-10-15",
            url="https://portal.ct.gov/DOAG/grants",
            grant_type="state",
            org_types=["nonprofit", "small_business"],
            industry_tags=["urban agriculture", "food access"],
            eligible_states=["CT"],
            eligible_cities=[],
            requirements="Project must involve active food production in Connecticut.",
            required_documents=["EIN", "project plan", "site plan"],
            c501c3_required=False,
            ein_required=True,
            status="active",
            fit_score=78,
            fit_reason="Statewide eligibility, agriculture focus matches, EIN required but no 501c3 needed",
        ),
        GrantObject(
            id="usda-cfp-003",
            name="USDA Community Food Projects Competitive Grant",
            funder="USDA",
            amount_min=10000,
            amount_max=400000,
            amount_text="$10,000–$400,000",
            deadline="2025-11-01",
            url="https://www.nifa.usda.gov/grants/programs/community-food-projects",
            grant_type="federal",
            org_types=["nonprofit"],
            industry_tags=["food access", "community development"],
            eligible_states=[],
            eligible_cities=[],
            requirements="Must address food security. Nonprofit with 501(c)(3) required. Match funding preferred.",
            required_documents=["501(c)(3) letter", "EIN", "board member list", "financial statements", "match funding documentation"],
            c501c3_required=True,
            ein_required=True,
            status="active",
            fit_score=61,
            fit_reason="Mission aligns strongly but federal scope requires established org and match funding",
        ),
    ]

    await emit(SSEEvent(agent="Grant Finder", status="done", result=[g.model_dump() for g in grants]))
    return grants
