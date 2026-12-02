# Threat model (draft, v0.1)

SecureScout reads job postings from the internet and, in later versions, drafts and sends email for a user. Both make it a target.

## Assets
- User's resume and profile (personal data)
- User's email account (later versions, test users only)
- Trust in the agent's verdicts ("this job is safe")

## Trust boundaries
1. Internet → agent: **every job posting is untrusted.**
2. Agent → LLM: only guarded, wrapped posting text crosses.
3. Agent → email: only approved drafts for `VERIFIED_ACTIVE` jobs cross.
4. User ↔ user: no data crosses (row-level security in v3).

## STRIDE

| Threat | Example | Control | Status |
|---|---|---|---|
| **S**poofing | Recruiter uses lookalike domain of a real company | Lookalike and free-email domain checks | Built, tested |
| **T**ampering | Posting hides instructions to change the agent's verdict | Injection guard (patterns, hidden HTML, zero-width, base64, entities); posting wrapped as data | Built, tested (20/20 red-team) |
| **R**epudiation | Can't tell why a job was blocked or an email sent | Evidence stored per check; audit log | Evidence built; audit log planned |
| **I**nformation disclosure | Posting tells agent to email the resume elsewhere | Exfiltration patterns blocked; LLM steps have no send rights | Guard built; send isolation planned |
| | User A reads User B's resume | Postgres row-level security + tests | Planned (v3 Phase 1) |
| **D**enial of service | Huge or malformed posting | Size limits, timeouts | Planned |
| **E**levation of privilege | AI verdict overrides a hard rule failure | `final_risk = max(rules, ai)`; any FAIL blocks active status; outreach gate in code | Built, tested |

## OWASP Top 10 for LLM Applications (selected)
- **Prompt injection:** guard + wrapping + no tools for posting-reading steps.
- **Sensitive information disclosure:** resume fields minimised; no send without approval.
- **Excessive agency:** autonomy levels L0/L1/L2; send step checks status, approval and cap in code.
- **Overreliance:** AI score can only raise risk, never lower it.

## Known gaps (v0.1)
- Pattern-based guard can be bypassed by novel phrasing. SentinelAI integration is the next layer.
- No LLM review yet; `ai_score` is an input.
- No web app, auth or storage yet.
