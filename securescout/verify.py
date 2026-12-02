"""Deterministic verification checks and risk scoring.

Rule: final_risk = max(rules_score, ai_score), and any FAIL blocks an active status
no matter what an AI assessment says.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

from . import guard
from .models import CheckResult, Job, Outcome, Status, Verification


@dataclass
class Config:
    flag_age_days: int = 30
    outdated_age_days: int = 60
    flag_points: int = 15
    flag_cap: int = 60


FREE_EMAIL_DOMAINS = {
    "gmail.com", "yahoo.com", "yahoo.co.in", "outlook.com", "hotmail.com",
    "rediffmail.com", "protonmail.com", "proton.me", "aol.com", "icloud.com", "live.com",
}

SCAM_PHRASES = [
    (r"\b(registration|application|processing|training|security)\s+(fee|deposit|charges?)\b", "asks for a fee"),
    (r"\b(pay|deposit|transfer)\b.{0,30}\b(rs\.?|inr|\u20b9|\$|usd)\s?\d", "asks for payment"),
    (r"\b(otp|one[- ]time password|bank account (number|details)|card number|cvv|upi pin)\b", "asks for banking credentials or OTP"),
    (r"\b(aadhaar|aadhar|pan card|passport)\b.{0,40}\b(before|to (apply|register|confirm))\b", "asks for ID documents up front"),
    (r"\b(guaranteed|100%)\s+(job|placement|offer|selection)\b", "guaranteed offer"),
    (r"\b(no interview|without (an )?interview)\b", "offer without interview"),
]

UNUSUAL_CHANNELS = r"\b(telegram|whatsapp only|contact (us )?on whatsapp|signal app)\b"


def _domain(email: str) -> str:
    return email.rsplit("@", 1)[-1].lower().strip() if "@" in email else ""


def _looks_like(official: str, other: str) -> bool:
    """True if `other` imitates `official` without being it or a real subdomain of it."""
    if not official or not other or other == official or other.endswith("." + official):
        return False
    brand = official.split(".")[0]
    other_base = other.split(".")[0]
    if len(brand) >= 4 and brand in other:
        return True
    # one-character edit distance on the brand (e.g. paloaltonetwork, crowdstr1ke)
    if abs(len(brand) - len(other_base)) <= 1 and len(brand) >= 5:
        diffs = sum(a != b for a, b in zip(brand, other_base)) + abs(len(brand) - len(other_base))
        return diffs == 1
    return False


def run_checks(job: Job, today: date, cfg: Config = Config()) -> list[CheckResult]:
    checks: list[CheckResult] = []
    text = f"{job.title}\n{job.description}".lower()

    # 1. Deadline
    if job.deadline is None:
        checks.append(CheckResult("deadline", Outcome.FLAG, "No application deadline listed"))
    elif job.deadline < today:
        checks.append(CheckResult("deadline", Outcome.FAIL, f"Deadline {job.deadline} has passed"))
    else:
        checks.append(CheckResult("deadline", Outcome.PASS, f"Deadline {job.deadline}"))

    # 2. Availability
    if job.url_live is False:
        checks.append(CheckResult("availability", Outcome.FAIL, "Posting URL no longer reachable"))
    elif job.on_official_site is False:
        checks.append(CheckResult("availability", Outcome.FLAG, "Not found on the company's official careers site"))
    elif job.on_official_site is None:
        checks.append(CheckResult("availability", Outcome.FLAG, "Official careers site not checked"))
    else:
        checks.append(CheckResult("availability", Outcome.PASS, "Listed on official careers site"))

    # 3. Age
    if job.posted_on is None:
        checks.append(CheckResult("age", Outcome.FLAG, "No posting date"))
    elif job.posted_on > today:
        checks.append(CheckResult("age", Outcome.FLAG, f"Posting date {job.posted_on} is in the future"))
    else:
        age = (today - job.posted_on).days
        if age > cfg.outdated_age_days and not job.on_official_site:
            checks.append(CheckResult("age", Outcome.FAIL, f"{age} days old and not confirmed on official site"))
        elif age > cfg.flag_age_days:
            checks.append(CheckResult("age", Outcome.FLAG, f"{age} days old"))
        else:
            checks.append(CheckResult("age", Outcome.PASS, f"{age} days old"))

    # 4. Recruiter domain
    rd = _domain(job.recruiter_email)
    if not rd:
        checks.append(CheckResult("domain", Outcome.PASS, "No recruiter email given"))
    elif _looks_like(job.company_domain, rd):
        checks.append(CheckResult("domain", Outcome.FAIL, f"Recruiter domain {rd} imitates {job.company_domain}"))
    elif rd in FREE_EMAIL_DOMAINS:
        checks.append(CheckResult("domain", Outcome.FLAG, f"Recruiter uses free email domain {rd}"))
    elif job.company_domain and not (rd == job.company_domain or rd.endswith("." + job.company_domain)):
        checks.append(CheckResult("domain", Outcome.FLAG, f"Recruiter domain {rd} differs from company domain {job.company_domain}"))
    else:
        checks.append(CheckResult("domain", Outcome.PASS, f"Recruiter domain {rd} matches company"))

    # 5. Scam signals
    scam_hits = [label for pattern, label in SCAM_PHRASES if re.search(pattern, text)]
    if scam_hits:
        checks.append(CheckResult("scam_signals", Outcome.FAIL, "; ".join(scam_hits)))
    elif re.search(UNUSUAL_CHANNELS, text):
        checks.append(CheckResult("scam_signals", Outcome.FLAG, "Unusual contact channel"))
    else:
        checks.append(CheckResult("scam_signals", Outcome.PASS, "No scam phrases found"))

    # 6. Integrity
    if not job.company.strip() or len(job.description.strip()) < 80:
        checks.append(CheckResult("integrity", Outcome.FLAG, "Missing company or very short description"))
    else:
        checks.append(CheckResult("integrity", Outcome.PASS, "Company and description present"))

    # 7. Prompt injection
    g = guard.scan(job.description)
    if g.blocked:
        checks.append(CheckResult("prompt_injection", Outcome.FAIL, "; ".join(g.findings)))
    elif g.severity > 0:
        checks.append(CheckResult("prompt_injection", Outcome.FLAG, "; ".join(g.findings)))
    else:
        checks.append(CheckResult("prompt_injection", Outcome.PASS, "No injection patterns"))

    return checks


def rules_score(checks: list[CheckResult], cfg: Config = Config()) -> int:
    if any(c.outcome is Outcome.FAIL for c in checks):
        return 100
    flags = sum(c.outcome is Outcome.FLAG for c in checks)
    return min(flags * cfg.flag_points, cfg.flag_cap)


def decide_status(checks: list[CheckResult], final_risk: int) -> Status:
    failed = {c.name for c in checks if c.outcome is Outcome.FAIL}
    if "deadline" in failed or "availability" in failed:
        return Status.EXPIRED
    if "age" in failed:
        return Status.OUTDATED
    if "scam_signals" in failed:
        return Status.SPAM
    if "domain" in failed:
        return Status.LIKELY_FAKE
    if "prompt_injection" in failed:
        return Status.SUSPICIOUS
    if final_risk > 80:
        return Status.LIKELY_FAKE
    if final_risk > 40:
        return Status.SUSPICIOUS
    availability = next((c for c in checks if c.name == "availability"), None)
    if final_risk <= 20 and availability and availability.outcome is Outcome.PASS:
        return Status.VERIFIED_ACTIVE
    return Status.POSSIBLY_ACTIVE


def verify(job: Job, today: date, ai_score: int = 0, cfg: Config = Config()) -> Verification:
    """Verify a job. `ai_score` comes from the (optional) LLM review; it can raise risk, never lower it."""
    checks = run_checks(job, today, cfg)
    rs = rules_score(checks, cfg)
    final = max(rs, max(0, min(ai_score, 100)))
    status = decide_status(checks, final)
    reasons = [f"{c.name}: {c.evidence}" for c in checks if c.outcome is not Outcome.PASS]
    return Verification(job.id, checks, rs, ai_score, final, status, reasons)


def find_duplicates(jobs: list[Job]) -> dict[str, str]:
    """Map duplicate job id -> canonical job id (first seen)."""
    def key(j: Job) -> str:
        norm = lambda s: re.sub(r"[^a-z0-9]", "", s.lower())
        return f"{norm(j.company)}|{norm(j.title)}|{norm(j.location)}"

    seen: dict[str, str] = {}
    urls: dict[str, str] = {}
    dupes: dict[str, str] = {}
    for j in jobs:
        url = re.sub(r"[?#].*$", "", j.url.lower()).rstrip("/")
        k = key(j)
        if k in seen:
            dupes[j.id] = seen[k]
        elif url in urls:
            dupes[j.id] = urls[url]
        else:
            seen[k] = j.id
            urls[url] = j.id
    return dupes
