"""Core data models for SecureScout."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from enum import Enum


class Outcome(str, Enum):
    PASS = "PASS"
    FLAG = "FLAG"
    FAIL = "FAIL"


class Status(str, Enum):
    VERIFIED_ACTIVE = "VERIFIED_ACTIVE"
    POSSIBLY_ACTIVE = "POSSIBLY_ACTIVE"
    OUTDATED = "OUTDATED"
    EXPIRED = "EXPIRED"
    DUPLICATE = "DUPLICATE"
    SUSPICIOUS = "SUSPICIOUS"
    LIKELY_FAKE = "LIKELY_FAKE"
    SPAM = "SPAM"
    NEEDS_MANUAL_REVIEW = "NEEDS_MANUAL_REVIEW"


# Statuses that may ever reach the outreach step. Enforced in code, not in a prompt.
OUTREACH_ALLOWED = {Status.VERIFIED_ACTIVE}


@dataclass
class Job:
    id: str
    title: str
    company: str
    description: str
    url: str
    source: str
    location: str = ""
    posted_on: date | None = None
    deadline: date | None = None
    on_official_site: bool | None = None  # None = not checked yet
    url_live: bool | None = None
    recruiter_email: str = ""
    company_domain: str = ""
    stipend_monthly_inr: int | None = None
    eligible_years: list[int] = field(default_factory=list)  # e.g. [2028, 2029]; empty = not stated
    required_years_experience: int = 0
    skills: list[str] = field(default_factory=list)
    remote: bool = False


@dataclass
class CheckResult:
    name: str
    outcome: Outcome
    evidence: str


@dataclass
class Verification:
    job_id: str
    checks: list[CheckResult]
    rules_score: int
    ai_score: int
    final_risk: int
    status: Status
    reasons: list[str]

    @property
    def outreach_allowed(self) -> bool:
        return self.status in OUTREACH_ALLOWED


@dataclass
class Profile:
    name: str
    graduation_year: int
    current_year_of_study: int
    skills: list[str]
    target_roles: list[str]
    locations: list[str]
    open_to_remote: bool = True
    paid_only: bool = False
    years_experience: int = 0


@dataclass
class Match:
    job_id: str
    score: int
    band: str
    matching_skills: list[str]
    missing_skills: list[str]
    eligible: bool
    shortlisted: bool
    reasons: list[str]
