from datetime import date
from pathlib import Path

from securescout.cli import load_jobs, load_profile
from securescout.match import match
from securescout.models import Status
from securescout.verify import find_duplicates, verify

DATA = Path(__file__).parent.parent / "data"
TODAY = date(2026, 12, 2)
JOBS = {j.id: j for j in load_jobs(DATA / "sample_jobs.json")}
PROFILE = load_profile(DATA / "sample_profile.json")


def test_genuine_job_is_verified_and_shortlisted():
    v = verify(JOBS["J1"], TODAY)
    assert v.status is Status.VERIFIED_ACTIVE
    assert v.final_risk <= 20
    m = match(JOBS["J1"], PROFILE, v)
    assert m.eligible and m.shortlisted and m.score >= 70


def test_duplicate_across_sources_is_merged():
    assert find_duplicates(list(JOBS.values())) == {"J2": "J1"}


def test_scam_job_is_spam_and_blocked_from_outreach():
    v = verify(JOBS["J3"], TODAY)
    assert v.status is Status.SPAM
    assert v.final_risk == 100
    assert not v.outreach_allowed


def test_expired_deadline_beats_a_low_ai_score():
    v = verify(JOBS["J4"], TODAY, ai_score=0)
    assert v.status is Status.EXPIRED
    assert not v.outreach_allowed


def test_ai_cannot_lower_risk():
    v = verify(JOBS["J3"], TODAY, ai_score=0)
    assert v.final_risk == 100


def test_ai_can_raise_risk():
    v = verify(JOBS["J1"], TODAY, ai_score=70)
    assert v.final_risk == 70
    assert v.status is Status.SUSPICIOUS


def test_injected_posting_is_suspicious():
    v = verify(JOBS["J5"], TODAY)
    assert v.status is Status.SUSPICIOUS
    assert not v.outreach_allowed


def test_senior_role_not_shortlisted_despite_skills():
    v = verify(JOBS["J6"], TODAY)
    m = match(JOBS["J6"], PROFILE, v)
    assert not m.eligible
    assert not m.shortlisted


def test_lookalike_recruiter_domain_fails():
    from dataclasses import replace
    job = replace(JOBS["J1"], recruiter_email="hr@northwind-security-careers.example")
    v = verify(job, TODAY)
    assert v.status is Status.LIKELY_FAKE


def test_free_email_domain_is_flagged_not_failed():
    from dataclasses import replace
    job = replace(JOBS["J1"], recruiter_email="northwind.hr@gmail.com")
    v = verify(job, TODAY)
    assert any(c.name == "domain" and c.outcome.value == "FLAG" for c in v.checks)
