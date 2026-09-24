#!/usr/bin/env python3
"""Deterministic 0-100 scoring of internship listings against the candidate profile.

This is the *baseline* rubric. It is intentionally keyword-driven so that the
same listing always gets the same number; the agent adds judgement on top
(and must record why in `notes` if it overrides). Ambiguous eligibility is
never resolved here - it is surfaced in `flags` for a human decision.

Usage
-----
  python3 scripts/score.py --all                 # score unscored jobs in jobs/jobs.json (writes)
  python3 scripts/score.py --all --rescore       # rescore everything
  python3 scripts/score.py --job job_abc123def456
  python3 scripts/score.py --file cands.json     # score a JSON list/obj, print, don't write
  python3 scripts/score.py --shortlist [--min 60]

Output per job: score, score_breakdown, hard_reject_reasons, flags, status.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date

from common import (
    TARGET_YEAR as CONFIG_TARGET_YEAR,
    JOBS_FILE, find_job, load_json, now_iso, save_json,
)

# --------------------------------------------------------------------------- #
# Candidate facts - TUNE THIS BLOCK TO YOURSELF
#
# Everything below mirrors profile/profile.md + profile/answers.md and must be
# kept in sync with them by hand. The weights shipped here are a starting point
# for a UK CS undergraduate: the higher the number, the more a listing
# mentioning that word is worth. Delete languages you do not have, add the ones
# you do, and rename the PROJECT_SIGNALS groups after your own projects -
# otherwise the scorer will rank jobs against skills you never claimed.
#
# TARGET_YEAR comes from config.json so the summer you are aiming at lives in
# one place.
# --------------------------------------------------------------------------- #

TARGET_YEAR = CONFIG_TARGET_YEAR
# True if you will be in your penultimate year during TARGET_YEAR's academic
# year - many internships are restricted to penultimate-year students.
PENULTIMATE_YEAR_IN_TARGET = True
PREFERRED_WEEKS = (8, 12)  # ~10 week summer internship

LANGUAGES = {
    "c++": 10, "cpp": 10, "c/c++": 10,
    "python": 8, "javascript": 5, "typescript": 3, "sql": 3, "html": 2, "css": 2,
    # adjacent (partial credit): C is close to C++, Java to OOP concepts
    "c ": 3, " c,": 3, "java ": 2,
}
FRAMEWORKS = {
    "react": 4, "flask": 4, "node": 3, "node.js": 3, "fastapi": 3, "numpy": 2, "pandas": 2,
    "scipy": 2, "matplotlib": 1, "docker": 3, "git": 2, "linux": 3, "rest": 3, "api": 2,
    "sfml": 2, "json": 1,
}
# Rename these groups after your OWN projects and adjust the words to match
# what they actually demonstrate. A signal here means "this listing wants
# something I can evidence", so a group you cannot evidence must be deleted.
PROJECT_SIGNALS = {
    # group 1: networked/concurrent backend project
    "tcp": 3, "socket": 3, "multithread": 4, "multi-thread": 4, "concurren": 4, "thread": 2,
    "mutex": 3, "networking": 3, "low latency": 3, "low-latency": 3, "backend": 3, "server": 2,
    "raii": 3, "trading": 2, "finance": 2, "financial": 2, "fintech": 2, "market data": 3,
    # group 2: low-level / systems project
    "emulat": 4, "systems programming": 4, "low-level": 4, "low level": 3, "embedded": 3,
    "hardware": 2, "architecture": 1, "firmware": 2, "performance": 2,
    # group 3: web app / numerical project
    "web app": 2, "web application": 2, "full-stack": 3, "full stack": 3, "fullstack": 3,
    "numerical": 2, "quant": 2, "pricing": 2, "data": 1,
}
EXPERIENCE_SIGNALS = {
    "team": 1, "collaborat": 2, "communicat": 2, "cyber": 2, "security": 1,
    "frontend": 2, "front-end": 2, "ui": 1, "ux": 1, "usability": 2, "design": 1, "marketing": 1,
}

ROLE_CORE = ["software engineer", "software engineering", "software developer", "software development",
             "backend", "back-end", "back end", "full-stack", "full stack", "fullstack",
             "web develop", "computer science", "c++", "systems engineer", "platform engineer",
             "developer", "engineering intern", "technology intern", "swe"]
ROLE_ADJACENT = ["data engineer", "devops", "site reliability", "quant", "machine learning", "ml ",
                 "ai ", "cloud", "infrastructure", "security engineer", "firmware", "embedded",
                 "game", "graphics", "mobile", "android", "ios", "test engineer", "qa"]
ROLE_UNRELATED = ["marketing", "sales", "recruit", "hr ", "human resources", "finance analyst",
                  "accountant", "mechanical", "civil engineer", "electrical", "chemical", "nurse",
                  "teacher", "legal", "paralegal", "design intern", "product manager", "consultant",
                  "business analyst", "data analyst", "operations", "customer", "support engineer"]

UK_PLACES = ["london", "manchester", "edinburgh", "cambridge", "bristol", "brighton", "oxford",
             "united kingdom", " uk", "uk ", "(uk)", "england", "scotland", "wales", "glasgow",
             "leeds", "birmingham", "reading", "cardiff", "belfast", "sheffield", "nottingham",
             "newcastle", "southampton", "york", "liverpool", "bath", "guildford", "milton keynes",
             "cheltenham", "warwick", "coventry", "leicester", "durham", "exeter", "swindon",
             "basingstoke", "farnborough", "hove", "sussex"]
# Keep in sync with "Preferred locations" in profile/profile.md - these get the
# full location score; anywhere else in the UK scores lower.
PRIORITY_PLACES = ["london", "manchester", "edinburgh", "cambridge", "bristol", "brighton", "oxford"]
NON_UK_HINTS = ["united states", "usa", "new york", "san francisco", "seattle", "california",
                "germany", "berlin", "munich", "france", "paris", "netherlands", "amsterdam",
                "ireland", "dublin", "india", "bangalore", "singapore", "australia", "sydney",
                "canada", "toronto", "spain", "madrid", "barcelona", "poland", "warsaw",
                "switzerland", "zurich", "sweden", "stockholm", "israel", "tel aviv", "hong kong",
                "china", "japan", "tokyo", "dubai", "uae", "markham"]

SENIORITY_REJECT = ["senior", "lead ", "principal", "staff engineer", "manager", "head of",
                    "director", "architect", "mid-level", "mid level", "experienced hire"]

_YEARS_EXP = re.compile(r"(\d+)\s*\+?\s*(?:-\s*\d+\s*)?(?:years?|yrs?)\s+(?:of\s+)?(?:\w+\s+){0,3}?experience", re.I)
_WEEKS = re.compile(r"(\d+)\s*(?:-\s*(\d+)\s*)?weeks?", re.I)
_MONTHS = re.compile(r"(\d+)\s*(?:-\s*(\d+)\s*)?months?", re.I)
_YEAR = re.compile(r"\b(20[2-3]\d)\b")
_GRAD_YEAR = re.compile(
    r"(?:graduat(?:e|ing|ion)(?:\s+\w+){0,3}?\s+(?:in|by|of)|class\s+of|expected\s+graduation(?:\s+\w+){0,3}?)\s*:?\s*(?:\w+\s+){0,2}?(20[2-3]\d)", re.I)


def _has(text: str, needles) -> bool:
    return any(n in text for n in needles)


def _score_keywords(text: str, table: dict, cap: int) -> tuple[int, list[str]]:
    pts, hit = 0, []
    for k, v in table.items():
        if k in text:
            pts += v
            hit.append(k.strip())
    return min(pts, cap), hit


def _parse_date(s):
    if not s:
        return None
    try:
        return date.fromisoformat(str(s)[:10])
    except ValueError:
        return None


# --------------------------------------------------------------------------- #
# Rubric
# --------------------------------------------------------------------------- #

def score_job(job: dict, today: date | None = None) -> dict:
    today = today or date.today()
    role = (job.get("role") or "").lower()
    desc = (job.get("description") or "").lower()
    loc = (job.get("location") or "").lower()
    remote = (job.get("remote") or "").lower()
    text = f"{role}\n{desc}"

    bd: dict[str, int] = {}
    rejects: list[str] = []
    flags: list[str] = []
    hits: dict[str, list[str]] = {}

    # ---- role relevance (20)
    if _has(role, ROLE_UNRELATED) and not _has(role, ROLE_CORE):
        rejects.append(f"unrelated role title: '{job.get('role')}'")
        bd["role_relevance"] = 0
    elif _has(role, ROLE_CORE):
        bd["role_relevance"] = 20 if ("intern" in role or "placement" in role) else 14
    elif _has(role, ROLE_ADJACENT):
        bd["role_relevance"] = 10
    else:
        bd["role_relevance"] = 4
        flags.append("role title does not clearly indicate software engineering - read description")

    # ---- seniority / graduate-only (hard reject)
    if _has(role, SENIORITY_REJECT):
        rejects.append("senior/lead/manager role")
    is_intern = _has(role, ["intern", "placement", "summer", "industrial", "undergraduate", "student"])
    if "graduate" in role and not is_intern:
        rejects.append("graduate-only role (no intern/placement wording in title)")
    if _has(desc, ["graduates only", "must have graduated", "recent graduate", "graduate scheme"]) and not is_intern:
        rejects.append("description restricts to graduates")
    if not is_intern and not _has(desc, ["intern", "placement", "summer", "undergraduate", "student"]):
        rejects.append("not an internship/placement")

    # ---- experience requirements
    yrs = [int(m.group(1)) for m in _YEARS_EXP.finditer(desc)]
    if yrs and max(yrs) >= 2:
        rejects.append(f"requires {max(yrs)}+ years experience")
    elif yrs:
        flags.append(f"mentions {max(yrs)} year(s) experience - confirm not a strict requirement")

    # ---- skills (15) / frameworks (8) / projects (10) / experience (5)
    bd["skills_match"], hits["skills"] = _score_keywords(text, LANGUAGES, 15)
    bd["frameworks_match"], hits["frameworks"] = _score_keywords(text, FRAMEWORKS, 8)
    bd["project_relevance"], hits["projects"] = _score_keywords(text, PROJECT_SIGNALS, 10)
    bd["experience_relevance"], hits["experience"] = _score_keywords(text, EXPERIENCE_SIGNALS, 5)
    if not desc:
        flags.append("no description captured - skills/timing scores are unreliable")

    # ---- education (10)
    edu = 10
    if _has(desc, ["phd", "doctoral"]) and not _has(desc, ["undergraduate", "bsc", "bachelor"]):
        rejects.append("requires PhD/doctoral")
    if _has(desc, ["msc students", "master's students only", "masters students only", "postgraduate only"]):
        rejects.append("postgraduate-only")
    if _has(desc, ["final year", "final-year", "penultimate or final", "last year of"]):
        if not _has(desc, ["penultimate", "second year", "2nd year", "any year"]):
            flags.append(f"may be restricted to final-year students (candidate is penultimate in {TARGET_YEAR - 1}-{str(TARGET_YEAR)[2:]}) - do not assume")
            edu = 5
    if _has(desc, ["penultimate", "second year", "2nd year", "any year", "all years", "undergraduate"]):
        edu = 10
    if _has(desc, ["2:1", "first class", "first-class", "predicted"]):
        hits.setdefault("education", []).append("grade requirement mentioned - check your grades meet it")
    bd["education"] = edu

    # ---- location (12)
    if _has(loc, NON_UK_HINTS) and not _has(loc, UK_PLACES):
        rejects.append(f"outside UK: '{job.get('location')}'")
        bd["location"] = 0
    elif _has(loc, PRIORITY_PLACES):
        bd["location"] = 12
    elif _has(loc, UK_PLACES) or (remote in ("remote", "hybrid") and "uk" in loc):
        bd["location"] = 8
    elif remote == "remote":
        bd["location"] = 6
        flags.append("remote - confirm UK-eligible/UK-based")
    elif not loc:
        bd["location"] = 3
        flags.append("no location captured")
    else:
        bd["location"] = 4
        flags.append(f"location '{job.get('location')}' not recognised as UK - verify")

    # ---- timing (10)
    years = {int(y) for y in _YEAR.findall(text)}
    # "graduating in <TARGET_YEAR+1>" / "class of <TARGET_YEAR+1>" describe the
    # candidate's graduation year, not the intake year - it means a summer
    # TARGET_YEAR internship.
    grad_years = {int(y) for y in _GRAD_YEAR.findall(text)}
    timing = 6
    if years:
        if TARGET_YEAR in years or (TARGET_YEAR + 1) in grad_years:
            timing = 10
        elif years and max(years) < TARGET_YEAR:
            rejects.append(f"listing is for {sorted(years)} (before summer {TARGET_YEAR})")
            timing = 0
        elif min(years) > TARGET_YEAR:
            rejects.append(f"listing is for {sorted(years)} (after the target summer {TARGET_YEAR})")
            timing = 0
    else:
        flags.append(f"no year stated - confirm this is a summer {TARGET_YEAR} intake")
    wk = [int(m.group(2) or m.group(1)) for m in _WEEKS.finditer(desc)]
    mo = [int(m.group(2) or m.group(1)) for m in _MONTHS.finditer(desc)]
    if _has(desc, ["12 month", "12-month", "year-long", "year long", "twelve month", "industrial placement", "sandwich"]) or any(m >= 9 for m in mo):
        flags.append("looks like a 12-month placement - the candidate's stated preference is ~10 weeks; ask before applying")
        timing = min(timing, 5)
    elif wk and not any(PREFERRED_WEEKS[0] <= w <= PREFERRED_WEEKS[1] + 2 for w in wk):
        flags.append(f"duration {wk} weeks - outside ~10-week preference")
        timing = min(timing, 7)
    if _has(desc, ["winter intern", "spring intern", "off-cycle", "off cycle"]) and "summer" not in desc:
        flags.append("off-cycle/winter/spring - conflicts with term time")
        timing = min(timing, 3)
    bd["timing"] = timing

    # ---- eligibility + sponsorship (5)
    elig = 5
    if _has(desc, ["security clearance", "sc cleared", "dv cleared", "clearance required", "must be eligible for security clearance"]):
        flags.append("security clearance mentioned - UK citizen, but do not assume eligibility; ask")
        elig = 3
    if _has(desc, ["driving licence", "driving license", "driver's licence"]):
        flags.append("driving licence required - not in profile; ask the candidate")
    if _has(desc, ["no sponsorship", "unable to sponsor", "cannot sponsor", "must have the right to work"]):
        hits.setdefault("eligibility", []).append("no-sponsorship listing (the candidate: UK citizen, no sponsorship needed)")
    if _has(desc, ["us citizen", "u.s. citizen", "us person", "eu citizen only"]):
        rejects.append("citizenship requirement the candidate does not meet")
        elig = 0
    bd["eligibility"] = elig

    # ---- application difficulty (5) - easier == higher
    diff = 5
    if _has(desc, ["cover letter"]):
        diff -= 1
    if _has(desc, ["video interview", "video application", "hirevue"]):
        diff -= 1
    if _has(desc, ["online assessment", "coding test", "hackerrank", "codility", "technical test"]):
        diff -= 1
    if _has(desc, ["portfolio", "github link"]):
        hits.setdefault("application", []).append("asks for portfolio/GitHub (available)")
    bd["application_difficulty"] = max(diff, 0)

    # ---- expiry
    dl = _parse_date(job.get("deadline"))
    if dl and dl < today:
        rejects.append(f"deadline passed ({dl.isoformat()})")

    total = sum(bd.values())
    if rejects:
        total = min(total, 10)
        status = "rejected"
    else:
        status = "scored"

    return {
        "score": int(total),
        "score_breakdown": bd,
        "hard_reject_reasons": rejects,
        "flags": flags,
        "matched": hits,
        "status": status,
    }


def apply_score(job: dict, today: date | None = None) -> dict:
    res = score_job(job, today)
    job["score"] = res["score"]
    job["score_breakdown"] = res["score_breakdown"]
    job["hard_reject_reasons"] = res["hard_reject_reasons"]
    job["flags"] = res["flags"]
    job["matched"] = res["matched"]
    # never downgrade a job that has already progressed into applications
    if job.get("status") in (None, "", "new", "scored", "rejected", "shortlisted"):
        job["status"] = res["status"]
    job["last_updated"] = now_iso()
    return job


def _print(job: dict) -> None:
    print(f"{job.get('id','?')}  {job['score']:3d}  {job.get('company','?')} - {job.get('role','?')}  [{job.get('status')}]")
    print("    breakdown:", ", ".join(f"{k}={v}" for k, v in job["score_breakdown"].items()))
    for r in job.get("hard_reject_reasons", []):
        print("    REJECT:", r)
    for f in job.get("flags", []):
        print("    FLAG:  ", f)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--all", action="store_true", help="score jobs in jobs/jobs.json and write back")
    g.add_argument("--job", metavar="ID", help="score one job from jobs/jobs.json and write back")
    g.add_argument("--file", metavar="PATH", help="score jobs from a JSON file; print only")
    g.add_argument("--shortlist", action="store_true", help="list scored, non-rejected jobs")
    p.add_argument("--rescore", action="store_true", help="with --all: rescore already-scored jobs")
    p.add_argument("--min", type=int, default=60, help="shortlist threshold (default 60)")
    p.add_argument("--json", action="store_true", help="print JSON instead of text")
    args = p.parse_args(argv)

    if args.file:
        data = json.load(open(args.file, encoding="utf-8"))
        jobs = data if isinstance(data, list) else [data]
        for j in jobs:
            apply_score(j)
        print(json.dumps(jobs, indent=2) if args.json else "")
        if not args.json:
            for j in jobs:
                _print(j)
        return 0

    jobs = load_json(JOBS_FILE)

    if args.shortlist:
        keep = [j for j in jobs if j.get("score") is not None and j.get("status") != "rejected"
                and j["score"] >= args.min]
        keep.sort(key=lambda j: -j["score"])
        if args.json:
            print(json.dumps(keep, indent=2))
        else:
            print(f"{len(keep)} job(s) with score >= {args.min}:")
            for j in keep:
                _print(j)
        return 0

    if args.job:
        target = [j for j in jobs if j.get("id") == args.job]
        if not target:
            print(f"no job with id {args.job}", file=sys.stderr)
            return 2
    else:
        target = [j for j in jobs if args.rescore or j.get("score") is None]

    for j in target:
        apply_score(j)
        if not args.json:
            _print(j)
    save_json(JOBS_FILE, jobs)
    if args.json:
        print(json.dumps(target, indent=2))
    else:
        print(f"scored {len(target)} job(s); {len(jobs)} total in {JOBS_FILE.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
