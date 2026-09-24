# SWE Job Application Agent — template

A Claude Code project that finds UK software engineering internships, scores
them against your profile, and prepares applications up to — but never
through — the submit button.

**Start with [`SETUP.md`](SETUP.md).** This template contains no personal data;
you fill in `config.json` and `profile/`.

## What it does

| | |
|---|---|
| `/find-jobs` | Searches LinkedIn and job boards, dedupes, scores, stores in `jobs/jobs.json` |
| `/review-jobs` | Shows the scored shortlist with score breakdowns and eligibility flags |
| `/apply JOB_ID` | Drives the real application form in a browser, generates answers from your profile, attaches your CV, then stops at the gate |
| `/review-applications` | Re-shows anything waiting on your decision |
| `/status` | Counts by state, CV presence, data validation, duplicate scan |

## The two rules it is built around

**It never fabricates.** Every fact in an application traces back to
`profile/profile.md` or `profile/answers.md`. If something is missing it goes
in `missing_information` and it asks you, rather than filling in something
plausible. That is the whole reason the profile files are worth writing
carefully.

**It never submits on its own.** Every application stops at a printed gate
showing exactly what would be sent, and needs an explicit approval phrase for
that specific application. `scripts/track.py submit` refuses to even record a
submission without your approval words *and* the site's own confirmation text.

## Layout

```
config.json          your name, application email, target year, approval state
profile/             profile.md, answers.md, cv.pdf  ← your data, nothing else has it
jobs/jobs.json       discovered + scored jobs
applications/        discovered → prepared → applied, or rejected
accounts/            which sites you have an account on (never passwords)
scripts/             track.py, score.py, dedupe.py, pw.py, snap.py, email_verify.py
.claude/skills/      the slash commands above
prompts/             answer-policy.md — how free-text answers get written
docs/runbook.md      operations + per-ATS notes
CLAUDE.md            the agent's standing instructions
```

Python 3 standard library only — nothing to install. Browser automation needs
`playwright-cli`.
