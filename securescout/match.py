"""Match a verified job against a candidate profile."""
from __future__ import annotations

from dataclasses import dataclass

from .models import Job, Match, Profile, Verification


@dataclass
class Weights:
    skills: int = 30
    role: int = 25
    eligibility: int = 20
    experience: int = 10
    location: int = 10
    pay: int = 5


def _band(score: int) -> str:
    if score >= 85:
        return "Excellent"
    if score >= 70:
        return "Strong"
    if score >= 50:
        return "Possible"
    return "Low"


def match(job: Job, profile: Profile, verification: Verification, w: Weights = Weights()) -> Match:
    reasons: list[str] = []
    have = {s.lower() for s in profile.skills}
    need = [s for s in job.skills]
    matching = [s for s in need if s.lower() in have]
    missing = [s for s in need if s.lower() not in have]
    skill_ratio = len(matching) / len(need) if need else 0.5

    title = job.title.lower()
    role_hit = any(any(word in title for word in r.lower().split()) for r in profile.target_roles)
    role_ratio = 1.0 if role_hit else 0.3

    # Eligibility: hard gate
    eligible = True
    if job.eligible_years and profile.graduation_year not in job.eligible_years:
        eligible = False
        reasons.append(f"Open to graduation years {job.eligible_years}; candidate graduates {profile.graduation_year}")
    if job.required_years_experience > profile.years_experience:
        eligible = False
        reasons.append(f"Needs {job.required_years_experience}+ years experience")
    if profile.paid_only and not job.stipend_monthly_inr:
        reasons.append("Unpaid or stipend not stated")
    elig_ratio = 1.0 if eligible else 0.0
    if not job.eligible_years:
        elig_ratio = 0.6
        reasons.append("Eligible year not stated — check before applying")

    exp_ratio = 1.0 if job.required_years_experience <= profile.years_experience else 0.0
    loc_ok = (job.remote and profile.open_to_remote) or any(
        l.lower() in job.location.lower() for l in profile.locations
    )
    loc_ratio = 1.0 if loc_ok else 0.2
    pay_ratio = 1.0 if job.stipend_monthly_inr else 0.3

    score = round(
        w.skills * skill_ratio + w.role * role_ratio + w.eligibility * elig_ratio
        + w.experience * exp_ratio + w.location * loc_ratio + w.pay * pay_ratio
    )
    total = w.skills + w.role + w.eligibility + w.experience + w.location + w.pay
    score = round(score * 100 / total) if total else 0

    # A high score never overrides failed eligibility or risk.
    shortlisted = eligible and verification.outreach_allowed and verification.final_risk <= 40 and score >= 70
    if not verification.outreach_allowed:
        reasons.append(f"Verification status {verification.status.value} — not eligible for outreach")

    return Match(job.id, score, _band(score), matching, missing, eligible, shortlisted, reasons)
