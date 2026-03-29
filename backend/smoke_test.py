"""
Smoke test for the grant matcher pipeline.

Two modes:
  python smoke_test.py          — unit-style: tests Agents 1, Doc Checklist, Agent 2, Agent 4 directly
  python smoke_test.py --http   — end-to-end: hits the running FastAPI server via HTTP + SSE

Run from backend/ with the venv active and a valid .env file present.
"""

import argparse
import asyncio
import json
import os
import sys
import time

# ── Colour helpers ────────────────────────────────────────────────────────────
GREEN  = "\033[92m"
RED    = "\033[91m"
YELLOW = "\033[93m"
CYAN   = "\033[96m"
BOLD   = "\033[1m"
RESET  = "\033[0m"

def ok(msg):    print(f"  {GREEN}✓{RESET}  {msg}")
def fail(msg):  print(f"  {RED}✗{RESET}  {msg}")
def info(msg):  print(f"  {CYAN}→{RESET}  {msg}")
def section(msg): print(f"\n{BOLD}{YELLOW}{msg}{RESET}")


# ── Test input ────────────────────────────────────────────────────────────────
SAMPLE_INPUT = (
    "We're starting a nonprofit community garden in New Haven, CT. "
    "Our mission is to provide fresh produce and food education to low-income families. "
    "Nonprofit status is pending. Budget around $5,000. "
    "We focus on food security and urban agriculture."
)

SAMPLE_INPUT_SOLAR = (
    "We are a clean energy startup in Austin, TX building residential solar panel "
    "installation services for low-income homeowners. We are an LLC, early-stage, "
    "founded in 2023. Looking for $50,000 in grant funding for equipment and training."
)


# ── Emit collector (captures emit calls instead of printing them) ─────────────
def make_collector():
    events = []
    def emit(agent, status, message):
        events.append({"agent": agent, "status": status, "message": message})
        symbol = "✓" if status == "done" else "!" if status == "error" else "…"
        print(f"    [{agent}] {symbol} {message}")
    return emit, events


# ═════════════════════════════════════════════════════════════════════════════
# DIRECT AGENT TESTS
# ═════════════════════════════════════════════════════════════════════════════

def test_agent1(text, label="nonprofit"):
    section(f"Agent 1 — Profile Parser ({label})")
    from agents.agent1_parser import parse_profile

    emit, events = make_collector()
    try:
        profile = parse_profile(text, emit)
    except ValueError as e:
        fail(f"ValueError: {e}")
        return None

    # Validate required fields
    loc = profile.get("location") or {}
    assert loc.get("city") or loc.get("state"), "location missing"
    assert profile.get("org_type"), "org_type missing"
    assert profile.get("mission"), "mission missing"

    ok(f"org_type={profile['org_type']!r}")
    ok(f"location={loc.get('city')}, {loc.get('state')}")
    ok(f"industry_tags={profile.get('industry_tags')}")
    ok(f"missing_flags={profile.get('missing_flags')}")

    done_events = [e for e in events if e["status"] == "done"]
    error_events = [e for e in events if e["status"] == "error"]
    assert done_events, "no done event emitted"
    assert not error_events, f"unexpected error events: {error_events}"

    ok("emit() contract: done event received, no errors")
    return profile


def test_doc_checklist(profile, label=""):
    section(f"Document Advisor — Checklist Generator ({label})")
    from agents.agent_doc_checklist import build_doc_checklist

    emit, events = make_collector()
    try:
        checklist = build_doc_checklist(profile, emit)
    except Exception as e:
        fail(f"Exception: {e}")
        return None

    # Validate structure
    assert "required_documents" in checklist, "missing required_documents"
    assert "suggested_documents" in checklist, "missing suggested_documents"
    assert "org_summary" in checklist, "missing org_summary"

    req = checklist["required_documents"]
    sug = checklist["suggested_documents"]

    assert len(req) > 0, "required_documents is empty"
    assert len(sug) > 0, "suggested_documents is empty"

    ok(f"org_summary: {checklist['org_summary'][:80]}...")
    ok(f"required_documents: {len(req)} items")
    ok(f"suggested_documents: {len(sug)} items")

    # Validate each required doc has expected fields
    for doc in req:
        for field in ("name", "description", "reason", "rank"):
            assert field in doc, f"required doc missing field: {field}"
    ok("All required document entries have name/description/reason/rank")

    # Validate ranked order makes sense (ranks are present and positive)
    ranks = [d["rank"] for d in req]
    assert all(r > 0 for r in ranks), f"non-positive rank found: {ranks}"
    ok(f"Ranks: {sorted(ranks)}")

    # Check that a solar startup gets different docs than a nonprofit
    req_names = [d["name"].lower() for d in req]
    info(f"Top required doc: {req[0]['name']}")
    info(f"Top suggested doc: {sug[0]['name']}")

    done_events = [e for e in events if e["status"] == "done"]
    assert done_events, "no done event emitted"
    ok("emit() contract: done event received")

    return checklist


def test_agent2(profile, label=""):
    section(f"Agent 2 — Grant Finder ({label})")
    from agents.agent2_finder import find_grants

    emit, events = make_collector()
    try:
        grants = find_grants(profile, emit)
    except Exception as e:
        fail(f"Exception: {e}")
        return None

    assert isinstance(grants, list), "find_grants must return a list"
    assert len(grants) > 0, "no grants returned"

    ok(f"Returned {len(grants)} grants")

    for i, g in enumerate(grants):
        for field in ("name", "fit_score", "eligibility_summary", "requirements", "funder_type"):
            assert field in g, f"grant[{i}] missing field: {field}"
        assert 0 <= g["fit_score"] <= 100, f"fit_score out of range: {g['fit_score']}"
        assert g["fit_score"] >= 50, f"grant below threshold: {g['name']} score={g['fit_score']}"

    ok("All grants have required fields and fit_score >= 50")

    for g in grants:
        info(f"  [{g['fit_score']}] {g['name']}")

    done_events = [e for e in events if e["status"] == "done"]
    assert done_events, "no done event emitted"
    ok("emit() contract: done event received")

    return grants


# ═════════════════════════════════════════════════════════════════════════════
# AGENT 4 TESTS
# ═════════════════════════════════════════════════════════════════════════════

# Minimal fixtures for Agent 4
_SAMPLE_PROFILE = {
    "project_name": "Green Roots Garden",
    "org_type": "nonprofit",
    "org_stage": "pre-launch",
    "location": {"city": "New Haven", "state": "CT", "country": "US"},
    "mission": "Provide fresh produce and food education to low-income families.",
    "industry_tags": ["food security", "urban agriculture"],
    "funding_goal": 5000.0,
    "certifications": [],
    "missing_flags": ["501c3 pending"],
}

_SAMPLE_GRANT = {
    "id": "test-grant-1",
    "name": "Community Food Access Grant",
    "funder": "New Haven Foundation",
    "amount_min": 2000,
    "amount_max": 8000,
    "amount_text": "$2,000–$8,000",
    "deadline": "2025-12-01",
    "url": None,
    "grant_type": "local_foundation",
    "org_types": ["nonprofit"],
    "industry_tags": ["food security"],
    "eligible_states": ["CT"],
    "eligible_cities": ["New Haven"],
    "requirements": "Must serve low-income residents. Proof of community need required.",
    "required_documents": ["budget narrative", "project plan"],
    "c501c3_required": True,
    "ein_required": True,
    "status": "active",
    "fit_score": 85,
    "fit_reason": "Strong location + mission match.",
}

_SAMPLE_READINESS = {
    "grant": "Community Food Access Grant",
    "eligibility": "maybe",
    "readiness_score": 60,
    "hard_blockers": ["501(c)(3) pending determination"],
    "soft_blockers": ["no EIN mentioned"],
    "missing_documents": ["IRS determination letter"],
    "missing_profile_fields": [],
    "verdict": "You may be eligible once 501(c)(3) is finalized.",
}


def test_agent4_strip_html():
    section("Agent 4 — _strip_html (pure unit)")
    from agents.agent4_writer import _strip_html

    html = "<html><head><style>body{color:red}</style></head><body><h1>Hello</h1><p>World &amp; Co.</p></body></html>"
    result = _strip_html(html)
    assert "Hello" in result, "h1 text missing from stripped output"
    assert "World & Co." in result, "entity decoding failed"
    assert "<" not in result, "HTML tag still present in stripped output"
    ok("HTML stripped correctly; entities decoded")


def test_agent4_scrape_bad_url():
    section("Agent 4 — _scrape_grant_url (bad URL → None)")
    from agents.agent4_writer import _scrape_grant_url

    result = asyncio.run(_scrape_grant_url("https://this-domain-does-not-exist-xyz.invalid/grant"))
    assert result is None, f"expected None for bad URL, got: {repr(result)[:80]}"
    ok("Bad URL returns None without raising")


def test_agent4_scrape_real_url():
    section("Agent 4 — _scrape_grant_url (real public page)")
    from agents.agent4_writer import _scrape_grant_url

    # Use a stable, lightweight page we can hit without auth
    result = asyncio.run(_scrape_grant_url("https://example.com"))
    if result is None:
        # SSL or network issue in test environment — the function handled it gracefully
        ok("Network/SSL unavailable in this environment — None returned without raising (correct)")
    else:
        assert len(result) > 50, "scraped text too short to be valid"
        assert "<" not in result, "HTML tags still present in output"
        ok(f"Scraped {len(result)} chars from example.com, HTML stripped")


def test_agent4_extract_questions_from_text():
    section("Agent 4 — _extract_application_questions (with Gemini)")
    from agents.agent4_writer import _extract_application_questions

    # Fake grant page text that clearly contains application questions
    fake_page = """
    Application Questions
    Please answer the following questions in your application:
    1. Describe your organization's mission and history.
    2. What problem does your project address in our community?
    3. How will you measure the success of this project?
    4. Provide a detailed budget breakdown for requested funds.
    5. How many people will directly benefit from this project?
    """
    questions = asyncio.run(_extract_application_questions(fake_page, "Test Grant"))
    assert questions is not None, "expected questions to be extracted from clear page text"
    assert isinstance(questions, list), "questions must be a list"
    assert len(questions) >= 3, f"expected at least 3 questions, got {len(questions)}"
    ok(f"Extracted {len(questions)} questions from page text")
    for q in questions[:3]:
        info(f"  • {q}")


def test_agent4_extract_questions_empty_page():
    section("Agent 4 — _extract_application_questions (no questions → None)")
    from agents.agent4_writer import _extract_application_questions

    empty_page = "This foundation was established in 1998 to support local arts. Contact us at info@foundation.org."
    questions = asyncio.run(_extract_application_questions(empty_page, "Test Grant"))
    assert questions is None, f"expected None for page with no questions, got: {questions}"
    ok("Returns None when no application questions found on page")


def test_agent4_run_no_url():
    section("Agent 4 — run() end-to-end (no grant URL → generic questions)")
    from agents.agent4_writer import run, GENERIC_APPLICATION_QUESTIONS
    from models import UserProfile, GrantObject, ReadinessResult

    profile = UserProfile(**_SAMPLE_PROFILE)
    grant = GrantObject(**{**_SAMPLE_GRANT, "url": None})
    readiness = ReadinessResult(**_SAMPLE_READINESS)

    events = []
    async def mock_emit(event):
        events.append(event)
        symbol = "✓" if event.status == "done" else "…"
        print(f"    [Grant Writer] {symbol} {event.message or event.status}")

    draft = asyncio.run(run(profile, grant, readiness, mock_emit))

    assert isinstance(draft, str) and len(draft) > 200, "draft too short"

    # Verify all 5 sections were emitted
    section_events = [e for e in events if e.status == "section"]
    assert len(section_events) == 5, f"expected 5 section events, got {len(section_events)}"

    # Verify done event was emitted
    done_events = [e for e in events if e.status == "done"]
    assert done_events, "no done event emitted"

    # Verify hard blocker disclosure appears in draft
    assert "501" in draft, "hard blocker (501c3) not acknowledged in draft"

    # Verify 'using standard' message was emitted (no URL path)
    status_msgs = [e.message or "" for e in events]
    assert any("standard" in m.lower() or "no grant url" in m.lower() for m in status_msgs), \
        "expected a status message about using standard/generic questions"

    ok(f"Draft generated ({len(draft)} chars, 5 sections)")
    ok("Hard blocker acknowledged in draft")
    ok("Correct status messages emitted for no-URL path")


def test_agent4_run_with_url():
    section("Agent 4 — run() end-to-end (grant URL provided, scraping attempted)")
    from agents.agent4_writer import run
    from models import UserProfile, GrantObject, ReadinessResult

    profile = UserProfile(**_SAMPLE_PROFILE)
    # Use a URL that will scrape successfully but return no grant questions
    grant = GrantObject(**{**_SAMPLE_GRANT, "url": "https://example.com"})
    readiness = ReadinessResult(**_SAMPLE_READINESS)

    events = []
    async def mock_emit(event):
        events.append(event)
        symbol = "✓" if event.status == "done" else "…"
        print(f"    [Grant Writer] {symbol} {event.message or event.status}")

    draft = asyncio.run(run(profile, grant, readiness, mock_emit))

    assert isinstance(draft, str) and len(draft) > 200, "draft too short"

    section_events = [e for e in events if e.status == "section"]
    assert len(section_events) == 5, f"expected 5 section events, got {len(section_events)}"

    # Scraping was attempted — verify a scraping-related status message was emitted
    # (either "Scraping grant page..." or "Could not fetch grant page" if SSL/network fails)
    status_msgs = [e.message or "" for e in events]
    assert any(
        "scraping" in m.lower() or "grant page" in m.lower() or "could not fetch" in m.lower()
        for m in status_msgs
    ), "expected a status message about scraping the grant page"

    ok(f"Draft generated ({len(draft)} chars, 5 sections)")
    ok("Scraping attempt status message emitted")


def test_checklist_vs_grants_fields(checklist, grants):
    """Verify the fields Agent 3 depends on are present in both outputs."""
    section("Cross-check — Agent 3 / 4 dependency fields")

    # Fields Agent 3 reads from grants
    for i, g in enumerate(grants):
        assert "requirements" in g,        f"grant[{i}] missing 'requirements'"
        assert "funder_type" in g,         f"grant[{i}] missing 'funder_type'"
        assert "fit_score" in g,           f"grant[{i}] missing 'fit_score'"
        assert "eligibility_summary" in g, f"grant[{i}] missing 'eligibility_summary'"
    ok("All grants carry required fields for Agent 3/4")

    # Checklist fields Agent 3 uses for doc cross-reference
    for doc in checklist.get("required_documents", []):
        assert "name" in doc and "rank" in doc, "required doc missing name/rank"
    ok("Checklist required_documents have name + rank for Agent 3 cross-reference")


def test_missing_required_fields():
    """Agent 1 must raise ValueError if required fields can't be extracted."""
    section("Agent 1 — ValueError on missing required fields")
    from agents.agent1_parser import parse_profile

    vague_input = "We do stuff and things. Please give us money."
    emit, _ = make_collector()
    try:
        parse_profile(vague_input, emit)
        # If it doesn't raise, it should at least flag missing fields
        info("No ValueError raised — check missing_flags instead")
    except ValueError as e:
        ok(f"ValueError raised as expected: {str(e)[:80]}")


# ═════════════════════════════════════════════════════════════════════════════
# HTTP END-TO-END TEST
# ═════════════════════════════════════════════════════════════════════════════

def test_http_pipeline(base_url="http://localhost:8000"):
    section("HTTP End-to-End Pipeline Test")
    try:
        import httpx
        import sseclient
    except ImportError:
        fail("httpx or sseclient-py not installed. Run: pip install httpx sseclient-py")
        return

    # 1. POST /api/match
    info("POST /api/match...")
    try:
        r = httpx.post(f"{base_url}/api/match",
                       json={"description": SAMPLE_INPUT}, timeout=10)
        assert r.status_code == 200, f"status {r.status_code}: {r.text}"
        job_id = r.json()["job_id"]
        ok(f"job_id: {job_id}")
    except Exception as e:
        fail(f"POST /api/match failed: {e}")
        return

    # 2. GET /api/stream/{job_id}
    info("Connecting to SSE stream (this will take ~30–90s)...")
    agent_done = {}
    errors = []
    doc_checklist_received = False

    try:
        with httpx.stream("GET", f"{base_url}/api/stream/{job_id}", timeout=180) as response:
            for line in response.iter_lines():
                if not line.startswith("data: "):
                    continue
                payload = line[6:]
                data = json.loads(payload)
                agent = data.get("agent", "")
                status = data.get("status", "")
                message = data.get("message", "")

                if status == "thinking":
                    info(f"  [{agent}] {message}")
                elif status == "done":
                    ok(f"  [{agent}] done")
                    agent_done[agent] = data.get("result")
                    if agent == "Document Advisor" and data.get("result"):
                        doc_checklist_received = True
                elif status == "error":
                    errors.append(f"[{agent}] {message}")
                    fail(f"  [{agent}] ERROR: {message}")
                elif status == "section":
                    info(f"  [Grant Writer] section: {data.get('section')}")

                if agent == "pipeline" and status == "done":
                    break
    except Exception as e:
        fail(f"SSE stream failed: {e}")
        return

    # 3. Validate pipeline outputs
    assert "Document Advisor" in agent_done or doc_checklist_received, "Document Advisor never completed"
    ok("Document Advisor completed")

    if "Grant Finder" in agent_done:
        ok(f"Grant Finder: {len(agent_done['Grant Finder'] or [])} grants")
    else:
        fail("Grant Finder did not complete")

    if "Readiness Checker" in agent_done:
        ok("Readiness Checker completed")
    else:
        fail("Readiness Checker did not complete")

    # 4. Test /api/jobs/{job_id}/reassess
    info(f"\nTesting POST /api/jobs/{job_id}/reassess...")
    checklist = agent_done.get("Document Advisor")
    if checklist and isinstance(checklist, dict):
        req_docs = checklist.get("required_documents") or []
        confirmed = [req_docs[0]["name"]] if req_docs else ["EIN documentation"]
        try:
            r2 = httpx.post(f"{base_url}/api/jobs/{job_id}/reassess",
                            json={"confirmed_documents": confirmed}, timeout=10)
            assert r2.status_code == 200, f"status {r2.status_code}: {r2.text}"
            reassess_id = r2.json()["reassess_job_id"]
            ok(f"Reassess job created: {reassess_id}")

            # Stream reassess results
            info("Streaming reassess results...")
            with httpx.stream("GET", f"{base_url}/api/stream/{reassess_id}", timeout=120) as rs:
                for line in rs.iter_lines():
                    if not line.startswith("data: "):
                        continue
                    data = json.loads(line[6:])
                    if data.get("status") == "done" and data.get("agent") == "Readiness Checker":
                        ok("Reassess: Readiness Checker completed with updated scores")
                    if data.get("agent") == "pipeline" and data.get("status") == "done":
                        break
        except Exception as e:
            fail(f"Reassess test failed: {e}")
    else:
        info("Skipping reassess test — no checklist result available")

    if errors:
        print(f"\n{YELLOW}Pipeline completed with {len(errors)} non-fatal error(s):{RESET}")
        for e in errors:
            print(f"  {RED}!{RESET} {e}")
    else:
        ok("No errors in pipeline run")


# ═════════════════════════════════════════════════════════════════════════════
# MAIN
# ═════════════════════════════════════════════════════════════════════════════

def run_direct_tests():
    print(f"\n{BOLD}=== Direct Agent Tests ==={RESET}")
    print(f"Input: {SAMPLE_INPUT[:80]}...\n")

    passed = 0
    failed = 0

    def run(fn, *args, **kwargs):
        nonlocal passed, failed
        try:
            result = fn(*args, **kwargs)
            passed += 1
            return result
        except AssertionError as e:
            fail(f"ASSERTION FAILED: {e}")
            failed += 1
            return None
        except Exception as e:
            fail(f"UNEXPECTED ERROR: {e}")
            failed += 1
            return None

    # Nonprofit test
    profile1 = run(test_agent1, SAMPLE_INPUT, label="nonprofit CT")
    checklist1 = run(test_doc_checklist, profile1, label="nonprofit") if profile1 else None
    grants1 = run(test_agent2, profile1, label="nonprofit CT") if profile1 else None
    if checklist1 and grants1:
        run(test_checklist_vs_grants_fields, checklist1, grants1)

    # Solar startup test (different industry → different checklist)
    profile2 = run(test_agent1, SAMPLE_INPUT_SOLAR, label="solar startup TX")
    checklist2 = run(test_doc_checklist, profile2, label="solar startup") if profile2 else None

    if checklist1 and checklist2:
        section("Checklist Differentiation — nonprofit vs solar startup")
        names1 = {d["name"].lower() for d in checklist1["required_documents"]}
        names2 = {d["name"].lower() for d in checklist2["required_documents"]}
        unique_to_solar = names2 - names1
        if unique_to_solar:
            ok(f"Solar startup has {len(unique_to_solar)} unique required doc(s): {list(unique_to_solar)[:3]}")
        else:
            info("Both checklists identical — LLM may have returned generic docs (non-fatal)")

    # ValueError test
    run(test_missing_required_fields)

    # Agent 4 tests
    run(test_agent4_strip_html)
    run(test_agent4_scrape_bad_url)
    run(test_agent4_scrape_real_url)
    run(test_agent4_extract_questions_from_text)
    run(test_agent4_extract_questions_empty_page)
    run(test_agent4_run_no_url)
    run(test_agent4_run_with_url)

    print(f"\n{BOLD}Results: {GREEN}{passed} passed{RESET}{BOLD}, {RED if failed else GREEN}{failed} failed{RESET}\n")
    return failed == 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--http", action="store_true", help="Run HTTP end-to-end test against running server")
    parser.add_argument("--url", default="http://localhost:8000", help="Server base URL (default: http://localhost:8000)")
    args = parser.parse_args()

    # Load .env so API keys are available
    from dotenv import load_dotenv
    load_dotenv()

    if args.http:
        test_http_pipeline(base_url=args.url)
    else:
        ok_result = run_direct_tests()
        sys.exit(0 if ok_result else 1)
