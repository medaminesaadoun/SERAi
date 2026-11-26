"""Rule-based risk scoring for SERAi v2.

The score comes from fixed rules over the questionnaire, so every point can be
explained. The LLM gets these numbers as input instead of inventing them.
Rules are documented in docs/v2-scoring-rules.md; keep both in sync.
"""
from __future__ import annotations

import re

from models import AnalysisRequest

WEIGHTS = {"people": 0.30, "technology": 0.25, "processes": 0.20, "digital_footprint": 0.25}

_EMPTY_PREFIXES = ("none", "n/a", "na", "unknown", "not found", "not assessed", "not specified", "no ")


def _given(text: str) -> bool:
    t = (text or "").strip().lower()
    return bool(t) and t != "no" and not t.startswith(_EMPTY_PREFIXES)


def _items(text: str) -> int:
    if not _given(text):
        return 0
    return len([p for p in re.split(r"[,;\n]", text) if p.strip()])


def _has(text: str, pattern: str) -> bool:
    # shortcut: plain keyword match, so "no API keys found" still counts; fine for a demo.
    return _given(text) and re.search(pattern, text, re.IGNORECASE) is not None


def _first_int(text: str) -> int:
    m = re.search(r"\d+", text or "")
    return int(m.group()) if m else 0


HIGH_VALUE_ROLE = r"\b(ceo|cfo|cto|coo|ciso|finance|financial|accounting|hr|human resources|admin|it|devops)\b"
NON_PROD = r"\b(staging|dev|admin|jenkins|test)\b"
WEAKNESS = r"bypass|vuln|unauth|\b401\b|default password"
SECRET = r"\bkeys?\b|token|password|credential|secret"
REPO_SECRET = r"\.env|\bkeys?\b|token|secret|password"
BREACH = r"breach|pwned|leak"
VERSION = r"\d+\.\d+"


def _exposure(req: AnalysisRequest) -> dict[str, list[tuple[int, str]]]:
    """Return the exposure rules that fired, as (points, label) per dimension."""
    p, t, pr, d = req.people, req.technology, req.processes, req.digital_footprint
    rules: dict[str, list[tuple[int, str]]] = {k: [] for k in WEIGHTS}

    def add(dim: str, cond, points: int, label: str) -> None:
        if cond and points:
            rules[dim].append((points, label))

    linkedin = sum(e.linkedin_visible for e in p.employees)
    add("people", linkedin, min(30, 6 * linkedin), f"{linkedin} employee(s) visible on LinkedIn")
    add("people", any(e.email_format.strip() for e in p.employees), 15, "Email format known")
    roles = sum(bool(re.search(HIGH_VALUE_ROLE, e.role, re.IGNORECASE)) for e in p.employees)
    add("people", roles, min(24, 8 * roles), f"{roles} high-value role(s) named")
    add("people", p.org_chart_exposed, 20, "Org chart exposed")
    add("people", _given(p.org_chart_details), 6, "Org chart details public")
    add("people", _first_int(p.total_employees_approx) > 50, 5, "Headcount over 50")

    services = _items(t.exposed_services)
    add("technology", services, min(32, 8 * services), f"{services} exposed service(s)/portal(s)")
    add("technology", _has(t.exposed_services, NON_PROD), 10, "Non-production or admin service exposed")
    add("technology", _has(t.exposed_services, WEAKNESS), 15, "Known weakness on an exposed service")
    tools = _items(t.job_posting_tools)
    add("technology", tools, min(15, 3 * tools), f"{tools} internal tool(s) revealed in job posts")
    add("technology", _given(t.public_tech_stack), 8, "Tech stack public")
    add("technology", _has(t.frameworks_visible, VERSION), 7, "Software versions disclosed")
    add("technology", _given(t.cloud_providers), 5, "Cloud providers known")

    process_fields = (pr.ticketing_system_name, pr.vendor_relationships, pr.internal_process_leaks)
    add("processes", pr.ticketing_system_visible, 15, "Ticketing system visible")
    add("processes", pr.onboarding_docs_public, 25, "Onboarding docs public")
    add("processes", any(_has(f, SECRET) for f in process_fields), 25, "Secrets mentioned in public process info")
    vendors = _items(pr.vendor_relationships)
    add("processes", vendors, min(20, 4 * vendors), f"{vendors} known vendor(s)/partner(s) to impersonate")
    add("processes", _given(pr.internal_process_leaks), 10, "Internal process details leaked")

    add("digital_footprint", _given(d.social_media_presence), 10, "Active social media presence")
    add("digital_footprint", _given(d.website_info), 5, "Website intelligence available")
    add("digital_footprint", _given(d.news_mentions), 10, "Press mentions with names")
    add("digital_footprint", _given(d.github_repos), 10, "Public GitHub repos")
    add("digital_footprint", _has(d.github_repos, REPO_SECRET), 20, "Secrets in public repos")
    add("digital_footprint", _given(d.pastebin_leaks), 25, "Data found on paste/leak sites")
    if _has(d.other_exposure, BREACH):
        add("digital_footprint", True, 20, "Breach exposure found")
    else:
        add("digital_footprint", _given(d.other_exposure), 8, "Other public exposure")
    return rules


# control -> (label, {dimension: reduction}); MFA is handled separately because of its scope.
CONTROLS = {
    "training": ("Security awareness training", {"people": 0.30}),
    "email_auth": ("Email authentication (SPF/DKIM/DMARC)", {"people": 0.15, "digital_footprint": 0.10}),
    "payment_verification": ("Payment / callback verification", {"processes": 0.25}),
    "secret_cleanup": ("Secret scanning and cleanup", {"processes": 0.20, "digital_footprint": 0.25}),
    "info_policy": ("Public information policy", {"people": 0.20, "digital_footprint": 0.15}),
}
MFA_FULL = {"technology": 0.30, "people": 0.10}
MFA_SCOPES = {"admin": {"technology": 0.15}, "remote": {"technology": 0.10}, "executives": {"people": 0.10}}


def _mfa_reduction(scopes: list[str]) -> dict[str, float]:
    if "all" in scopes:
        return dict(MFA_FULL)
    red: dict[str, float] = {}
    for s in scopes:
        for dim, r in MFA_SCOPES.get(s, {}).items():
            red[dim] = min(MFA_FULL[dim], red.get(dim, 0) + r)
    return red


def format_breakdown(breakdown: list[dict]) -> str:
    """Breakdown as plain-text lines, for LLM prompts (analysis and chat)."""
    lines = []
    for b in breakdown:
        dim = f"[{b['dimension']}] " if b["dimension"] else ""
        if b["kind"] == "exposure":
            lines.append(f"- {dim}+{b['value']} {b['label']}")
        elif b["kind"] == "control":
            lines.append(f"- {dim}{b['value']}% {b['label']} in place")
        else:
            lines.append(f"- {dim}{b['label']}")
    return "\n".join(lines)


def risk_level(score: int) -> str:
    # Same thresholds as the PDF report colours.
    return "CRITICAL" if score >= 75 else "HIGH" if score >= 50 else "MEDIUM" if score >= 25 else "LOW"


def score(req: AnalysisRequest) -> dict:
    """Compute dimension/global scores plus a human-readable breakdown."""
    breakdown: list[dict] = []
    raw: dict[str, int] = {}
    for dim, fired in _exposure(req).items():
        raw[dim] = min(100, sum(pts for pts, _ in fired))
        breakdown += [{"dimension": dim, "kind": "exposure", "value": pts, "label": lbl} for pts, lbl in fired]

    c = req.controls
    applied: list[tuple[str, dict[str, float]]] = []
    if c.mfa == "yes":
        red = _mfa_reduction(c.mfa_scope)
        applied.append(("MFA", red))
        if "all" not in c.mfa_scope:
            breakdown.append({"dimension": "technology", "kind": "gap", "value": 0, "label": "MFA not on all employees"})
    elif c.mfa == "unsure":
        breakdown.append({"dimension": None, "kind": "unknown", "value": 0, "label": "MFA status unknown, verify"})
    for key, (label, red) in CONTROLS.items():
        answer = getattr(c, key)
        if answer == "yes":
            applied.append((label, red))
        elif answer == "unsure":
            breakdown.append({"dimension": None, "kind": "unknown", "value": 0, "label": f"{label} status unknown, verify"})

    factor = {dim: 1.0 for dim in WEIGHTS}
    for label, red in applied:
        for dim, r in red.items():
            factor[dim] *= 1 - r
            breakdown.append({"dimension": dim, "kind": "control", "value": -round(r * 100), "label": label})

    dims = {dim: round(raw[dim] * factor[dim]) for dim in WEIGHTS}
    global_score = round(sum(WEIGHTS[dim] * dims[dim] for dim in WEIGHTS))
    return {
        "global_score": global_score,
        "risk_level": risk_level(global_score),
        "dimension_scores": dims,
        "score_breakdown": breakdown,
    }
