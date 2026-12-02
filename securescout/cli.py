"""Command-line demo: verify and match sample jobs against a sample profile.

Usage:
    python -m securescout.cli data/sample_jobs.json data/sample_profile.json --today 2026-12-02
"""
from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path

from .match import match
from .models import Job, Profile
from .verify import find_duplicates, verify


def _d(v):
    return date.fromisoformat(v) if v else None


def load_jobs(path: Path) -> list[Job]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    jobs = []
    for r in raw:
        r = dict(r)
        r["posted_on"] = _d(r.get("posted_on"))
        r["deadline"] = _d(r.get("deadline"))
        jobs.append(Job(**r))
    return jobs


def load_profile(path: Path) -> Profile:
    return Profile(**json.loads(path.read_text(encoding="utf-8")))


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="SecureScout demo")
    p.add_argument("jobs", type=Path)
    p.add_argument("profile", type=Path)
    p.add_argument("--today", type=date.fromisoformat, default=date.today())
    p.add_argument("--json", action="store_true", help="print JSON instead of a table")
    args = p.parse_args(argv)

    jobs = load_jobs(args.jobs)
    profile = load_profile(args.profile)
    dupes = find_duplicates(jobs)

    rows = []
    for job in jobs:
        if job.id in dupes:
            rows.append({"id": job.id, "company": job.company, "title": job.title,
                         "status": "DUPLICATE", "risk": "-", "match": "-", "shortlisted": False,
                         "why": [f"duplicate of {dupes[job.id]}"]})
            continue
        v = verify(job, args.today)
        m = match(job, profile, v)
        rows.append({"id": job.id, "company": job.company, "title": job.title,
                     "status": v.status.value, "risk": v.final_risk, "match": m.score,
                     "shortlisted": m.shortlisted, "why": v.reasons + m.reasons})

    if args.json:
        print(json.dumps(rows, indent=2, default=str))
        return 0

    print(f"\nSecureScout — {len(jobs)} postings checked for {profile.name} on {args.today}\n")
    print(f"{'ID':<6}{'COMPANY':<24}{'STATUS':<20}{'RISK':>5}{'MATCH':>7}  SHORTLIST")
    print("-" * 78)
    for r in rows:
        print(f"{r['id']:<6}{r['company'][:23]:<24}{r['status']:<20}{str(r['risk']):>5}{str(r['match']):>7}  {'YES' if r['shortlisted'] else '-'}")
    print("\nWhy:")
    for r in rows:
        if r["why"]:
            print(f"  {r['id']}: " + " | ".join(r["why"][:3]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
