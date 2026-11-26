"""Checks for scoring.py. Run: python test_scoring.py (or pytest) from backend/."""
from models import AnalysisRequest
from scoring import score, risk_level

TUNPAY = {
    "company_name": "TunPay",
    "authorized": True,
    "people": {
        "employees": [
            {"name": "Youssef Ben Salah", "role": "CEO & Co-Founder", "linkedin_visible": True, "email_format": "youssef.bensalah@tunpay.tn"},
            {"name": "Inès Trabelsi", "role": "CTO", "linkedin_visible": True, "email_format": "ines.trabelsi@tunpay.tn"},
            {"name": "Mehdi Hammami", "role": "Head of Compliance", "linkedin_visible": True, "email_format": "mehdi.hammami@tunpay.tn"},
            {"name": "Fatma Khelifi", "role": "Finance Manager", "linkedin_visible": True, "email_format": "fatma.khelifi@tunpay.tn"},
            {"name": "Ahmed Bouazizi", "role": "Senior DevOps Engineer", "linkedin_visible": True, "email_format": "ahmed.bouazizi@tunpay.tn"},
        ],
        "org_chart_exposed": True,
        "org_chart_details": "Full org chart visible on LinkedIn company page.",
        "total_employees_approx": "85",
    },
    "technology": {
        "public_tech_stack": "Next.js 14 frontend, Node.js 20 + Python 3.12 backend, PostgreSQL 16, Redis, Kubernetes on AWS EKS",
        "job_posting_tools": "Recent job posts mention Jira, Confluence, GitHub Enterprise, Datadog, PagerDuty, Sentry, Auth0, Stripe, Twilio",
        "exposed_services": "staging.tunpay.tn (401 bypass on /api/admin), admin.tunpay.tn (Cloudflare-protected), dev.tunpay.tn (Jenkins exposed), vpn.tunpay.tn (Cisco AnyConnect), status.tunpay.tn (Statuspage)",
        "cloud_providers": "AWS primary, Cloudflare CDN, Twilio for SMS OTP",
        "frameworks_visible": "Next.js (X-Powered-By header), React 18, Tailwind CSS, Nginx 1.25, jQuery 3.7",
    },
    "processes": {
        "ticketing_system_visible": True,
        "ticketing_system_name": "Jira (referenced in CEO's LinkedIn post)",
        "onboarding_docs_public": True,
        "vendor_relationships": "Twilio (SMS), AWS (cloud), Cloudflare (CDN/DDoS), Stripe (card processing), Auth0 (auth), Datadog (monitoring), Mailgun (transactional email), BCT (regulator)",
        "internal_process_leaks": "Engineering blog post describes internal code review process and references the GitHub org name.",
    },
    "digital_footprint": {
        "social_media_presence": "LinkedIn company page active with 78 employees tagged.",
        "website_info": "tunpay.tn static marketing site on Cloudflare.",
        "news_mentions": "TechCrunch Africa article on Series A funding round.",
        "github_repos": "tunpay/legacy-portal (PUBLIC, contains .env.example with real Supabase project URL and anon key)",
        "pastebin_leaks": "None found",
        "other_exposure": "HaveIBeenPwned shows 3 employee email addresses in the 2024 Collection #1 breach.",
    },
}

EMPTY = {
    "company_name": "Nothing Inc", "authorized": True,
    "people": {}, "technology": {}, "processes": {}, "digital_footprint": {},
}


def req(base, **controls):
    return AnalysisRequest(**{**base, "controls": controls})


def test_tunpay_no_controls():
    r = score(req(TUNPAY))
    assert r["dimension_scores"] == {"people": 100, "technology": 92, "processes": 70, "digital_footprint": 75}, r["dimension_scores"]
    assert (r["global_score"], r["risk_level"]) == (86, "CRITICAL")
    # every control defaults to "unsure", so each one is flagged
    assert sum(b["kind"] == "unknown" for b in r["score_breakdown"]) == 6


def test_tunpay_with_controls():
    r = score(req(TUNPAY, mfa="yes", mfa_scope=["all"], training="yes", secret_cleanup="yes",
                  email_auth="no", payment_verification="no", info_policy="no"))
    assert r["dimension_scores"] == {"people": 63, "technology": 64, "processes": 56, "digital_footprint": 56}, r["dimension_scores"]
    assert (r["global_score"], r["risk_level"]) == (60, "HIGH")
    assert not any(b["kind"] in ("unknown", "gap") for b in r["score_breakdown"])


def test_partial_mfa_adds_up_and_flags_gap():
    r = score(req(TUNPAY, mfa="yes", mfa_scope=["admin", "remote"]))
    assert r["dimension_scores"]["technology"] == round(92 * 0.75)
    assert any(b["kind"] == "gap" for b in r["score_breakdown"])
    # all partial scopes together never beat "all" (regular staff are still uncovered)
    full = score(req(TUNPAY, mfa="yes", mfa_scope=["all"]))["dimension_scores"]
    every = score(req(TUNPAY, mfa="yes", mfa_scope=["admin", "remote", "executives"]))["dimension_scores"]
    assert all(every[d] >= full[d] for d in full), (every, full)


def test_empty_form_is_zero_and_v1_payload_loads():
    r = score(AnalysisRequest(**EMPTY))  # no "controls" key, like a v1 profile
    assert r["global_score"] == 0 and r["risk_level"] == "LOW"
    assert not any(b["kind"] == "exposure" for b in r["score_breakdown"])


def test_none_values_count_as_empty():
    r = score(req({**EMPTY, "digital_footprint": {"pastebin_leaks": "None found", "github_repos": "N/A"}}))
    assert r["dimension_scores"]["digital_footprint"] == 0


def test_risk_thresholds():
    assert [risk_level(s) for s in (0, 24, 25, 49, 50, 74, 75, 100)] == \
        ["LOW", "LOW", "MEDIUM", "MEDIUM", "HIGH", "HIGH", "CRITICAL", "CRITICAL"]


def test_llm_scores_are_overridden_and_prompt_has_them():
    from llm import _finalize, build_user_prompt
    request = req(TUNPAY)
    prompt = build_user_prompt(request)
    assert "Global: 86/100 (CRITICAL)" in prompt and "+20 Org chart exposed" in prompt
    # an LLM that ignores the fixed scores gets overridden
    fake_llm = {
        "global_score": 12, "risk_level": "LOW",
        "dimension_scores": {"people": 1, "technology": 2, "processes": 3, "digital_footprint": 4},
        "priority_targets": [], "recommendations": [], "executive_summary": "x",
        "attack_scenarios": [{"title": "CEO BEC", "type": "BEC", "mitre_technique": "T1566",
                              "description": "d", "likelihood": "HIGH", "impact": "HIGH"}],
    }
    result = _finalize(fake_llm, request)
    assert (result.global_score, result.risk_level) == (86, "CRITICAL")
    assert result.dimension_scores.processes == 70 and result.score_breakdown
    assert result.attack_scenarios[0].mitre_tactic  # tactic backfill still runs


def test_what_if_endpoint(tmp_path=None):
    import asyncio, tempfile
    from pathlib import Path
    from fastapi.testclient import TestClient
    import database, main
    database.DB_PATH = Path(tmp_path or tempfile.mkdtemp()) / "test.db"
    asyncio.run(database.init_db())
    aid = asyncio.run(database.save_analysis(company_name="TunPay", form_data=TUNPAY, analysis_result={}))
    c = TestClient(main.app)
    base = c.post(f"/api/analyses/{aid}/score").json()  # no body: stored controls (v1 form = all unsure)
    assert base["global_score"] == 86 and base["controls"]["mfa"] == "unsure"
    what_if = c.post(f"/api/analyses/{aid}/score",
                     json={"mfa": "yes", "mfa_scope": ["all"], "training": "yes", "secret_cleanup": "yes"}).json()
    assert (what_if["global_score"], what_if["risk_level"]) == (60, "HIGH")
    assert c.post("/api/analyses/nope/score").status_code == 404


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
