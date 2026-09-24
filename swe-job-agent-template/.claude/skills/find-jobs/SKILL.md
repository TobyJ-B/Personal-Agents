---
name: find-jobs
description: Discover UK summer software engineering internships for the target year in config.json (LinkedIn first, then other boards), dedupe, score and store them in jobs/jobs.json. Never creates accounts or applies.
---

# /find-jobs [optional search focus, e.g. "C++ London"]

Read first: `CLAUDE.md`, `profile/profile.md`, `profile/answers.md`, `docs/runbook.md`.

## Steps

1. **Session check (LinkedIn only).**
   `playwright-cli -s=linkedin open https://www.linkedin.com/jobs/ --profile=.playwright/linkedin-profile`
   then `python3 scripts/snap.py -s linkedin`. If the page is a sign-in page or any
   verification/challenge appears, STOP and ask the candidate to log in in that window. Do not type credentials.
2. **Search.** Run several searches (default set, unless $ARGUMENTS narrows it):
   Substitute `YEAR` with `target_year` from `config.json`:
   - "software engineer intern YEAR", "software engineering internship summer YEAR",
     "software developer intern", "backend engineer intern", "full stack intern",
     "C++ intern", "computer science internship YEAR"
   - Location filter: United Kingdom; then the cities under **Preferred locations**
     in `profile/profile.md`.
   - Prefer listings posted in the last month. Use the accessibility snapshot; paginate at most ~5 pages per query.
3. **For each promising listing**, open it and capture: company, role, url (LinkedIn view URL),
   location, posted date, deadline if shown, the **full** description text, and — if the listing
   has an "Apply on company website" link — follow it and record that as `url`, keeping the
   LinkedIn URL in `listing_url`. Set `source` to where the *application* lives
   (greenhouse/lever/workday/company/linkedin/…).
4. **Dedupe before writing.** Write candidates to a scratch JSON list, then
   `python3 scripts/dedupe.py filter --file <scratch>.json` and keep only `new`.
5. **Store + score.** `python3 scripts/track.py add-job --file <new>.json` then
   `python3 scripts/score.py --all`.
6. **Report** `python3 scripts/score.py --shortlist --min 55` plus a line per hard-rejected job
   with its reason. Note any `FLAG`s that need the candidate's decision (final-year-only, placements, clearance).

## Rules
- Do not create accounts, do not open application forms beyond reading the description, do not apply.
- Don't resolve ambiguous eligibility yourself — leave it as a flag.
- If LinkedIn rate-limits or shows a challenge, stop and tell the candidate.
- Other boards (Greenhouse/Lever/Workday/Indeed/company pages) only after LinkedIn is exhausted or if $ARGUMENTS asks.
