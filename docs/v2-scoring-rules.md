# v2 scoring rules (draft, for review)

Goal: the risk score comes from fixed rules over the questionnaire, so it can be explained point by point.
The LLM gets the computed scores as input and writes the scenarios, targets and summary around them.

## How it's computed

1. Each **dimension** adds up exposure points, capped at 100.
2. **Existing controls** (a new form section, also the what-if toggles) cut a dimension by a percentage.
3. **Global score** = weighted average: People 30%, Technology 25%, Processes 20%, Digital footprint 25%.
4. **Risk level**: ≥75 CRITICAL, ≥50 HIGH, ≥25 MEDIUM, else LOW. These are the same thresholds the PDF report already colours by.

"Empty" means blank or a "none / n/a / not found / unknown" value.
"List" means items split on commas or new lines.
Every rule that fires is returned as a line, e.g. `+20 Org chart exposed`. That's the score breakdown shown in the UI.

## Exposure rules

### People (max 100)
| Rule | Points |
|---|---|
| Each employee with LinkedIn visible | +6 (cap 30) |
| Email format known (any employee) | +15 |
| Each high-value role named (CEO, CFO, CTO, finance, HR, admin, IT, devops) | +8 (cap 24) |
| Org chart exposed | +20 |
| Org chart details given | +6 |
| Headcount > 50 | +5 |

### Technology (max 100)
| Rule | Points |
|---|---|
| Each exposed service/portal | +8 (cap 32) |
| Non-production or admin service exposed (`staging`, `dev`, `admin`, `jenkins`, `test`) | +10 |
| Known weakness mentioned (`bypass`, `vuln`, `unauth`, `401`, `default password`) | +15 |
| Each tool revealed in job posts | +3 (cap 15) |
| Public tech stack given | +8 |
| Versions disclosed (a number like `1.25` in frameworks) | +7 |
| Cloud providers given | +5 |

### Processes (max 100)
| Rule | Points |
|---|---|
| Ticketing system visible | +15 |
| Onboarding docs public | +25 |
| Secrets mentioned in process text (`key`, `token`, `password`, `credential`, `secret`) | +25 |
| Each known vendor/partner (impersonation surface) | +4 (cap 20) |
| Other internal process leaks given | +10 |

### Digital footprint (max 100)
| Rule | Points |
|---|---|
| Social media presence given | +10 |
| Website info given | +5 |
| News/press mentions given | +10 |
| Public GitHub repos given | +10 |
| Secrets in repos (`.env`, `key`, `token`, `secret`, `password`) | +20 |
| Paste/leak sites: something found | +25 |
| Breach exposure in other exposure (`breach`, `pwned`, `leak`) | +20 (else +8 if given) |

## Existing controls (new form section = what-if toggles)

Each control is a three-way answer: **Yes / Not sure / No**. The default is "Not sure", so v1 profiles still load.
- **No**: no reduction.
- **Not sure**: no reduction, plus a breakdown line `? <control> unknown, verify` (a finding in itself).
- **Yes**: the reduction below. For MFA it depends on scope.

Reductions on the same dimension multiply together.

### MFA: expands when "Yes"
Question: "MFA enabled?" (Yes / Not sure / No). If Yes, it asks "Where?" with multi-select:

| Scope | Effect |
|---|---|
| All employees (everywhere) | Technology −30%, People −10% (full effect; the other options are skipped) |
| Admin / IT accounts | Technology −15% |
| Remote access (VPN, portals, email login) | Technology −10% |
| Executives / finance | People −10% |

Partial scopes add up, capped at the full effect. Example: admin + remote access = Technology −25%.
In the breakdown, the gap gets its own line: "MFA not on all employees". That ties straight into a recommendation.

### Other controls (simple Yes / Not sure / No)
| Control | Effect when Yes | MITRE mitigation |
|---|---|---|
| MFA (see above) | up to Technology −30%, People −10% | M1032 |
| Security awareness training | People −30% | M1017 |
| Email authentication (SPF/DKIM/DMARC) + filtering | People −15%, Footprint −10% | M1054 |
| Payment / callback verification procedure (anti-BEC) | Processes −25% | M1017 |
| Secret scanning + cleanup of public docs/repos | Processes −20%, Footprint −25% | to confirm |
| Public information policy (org chart, staff posts) | People −20%, Footprint −15% | M1056 |

## Check against the TunPay demo (no controls)
| Dimension | Points |
|---|---|
| People | 30 + 15 + 24 + 20 + 6 + 5 = **100** |
| Technology | 32 + 10 + 15 + 15 + 8 + 7 + 5 = **92** |
| Processes | 15 + 25 + 0 + 20 + 10 = **70** (the API keys in the demo file sit in the onboarding note, which the form stores only as yes/no) |
| Digital footprint | 10 + 5 + 10 + 10 + 20 + 0 + 20 = **75** |
| **Global** | 0.3·100 + 0.25·92 + 0.2·70 + 0.25·75 = **86, CRITICAL** |

With MFA (all employees) + training + secret cleanup set to Yes: People 63, Technology 64, Processes 56, Footprint 56, so **Global 60, HIGH**.
That's the "before/after" story for the demo.

## Where it lives
- `backend/scoring.py`: `score(request)` returns the scores plus `score_breakdown`. Tests are in `backend/test_scoring.py`.
- `models.py`: `ControlsData` (every answer defaults to "unsure") on `AnalysisRequest`, and `score_breakdown` on `AnalysisResult`.
- `llm.py`: the prompt gets the fixed scores and the breakdown, and `_finalize()` overwrites any scores the LLM returns.
- `POST /api/analyses/{id}/score`: re-scores a saved analysis with other controls (no LLM). The DEF what-if tile uses it.
- Frontend:
  - the "Contrôles" form step (`sections/ControlsSection.jsx`)
  - a "Why this score" tile in both modes
  - the what-if tile in DEF mode only
  - The rules exist only in Python; the toggles need the backend running, so they're not available in demo mode.
