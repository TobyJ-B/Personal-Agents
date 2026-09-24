---
name: review-jobs
description: Show the scored internship shortlist from jobs/jobs.json with breakdowns, flags and reject reasons so the candidate can choose what to apply to. Read-only.
---

# /review-jobs [--min N] [JOB_ID]

No browsing, no external actions.

1. If a JOB_ID is given: `python3 scripts/track.py show JOB_ID` and summarise the description,
   requirements, timing, location, flags and why it scored what it did. Recommend apply / skip / ask.
2. Otherwise: `python3 scripts/score.py --shortlist --min ${N:-55}` and also list rejected jobs
   (`python3 scripts/score.py --shortlist --min 0` shows everything non-rejected; rejected ones are in
   `jobs/jobs.json` with `status: rejected`). Present a compact table: id, score, company, role,
   location, deadline, flags.
3. Ask the candidate which ids to move forward. For each chosen id, set `status: shortlisted` in
   `jobs/jobs.json` (edit the record; keep the id unchanged). For any the candidate rejects,
   `python3 scripts/track.py reject JOB_ID --reason "..."`.
4. If a job has a flag about eligibility/timing, ask the candidate the specific question rather than guessing.
