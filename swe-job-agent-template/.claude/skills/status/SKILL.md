---
name: status
description: Project health — job/application counts by state, CV presence, data validation, duplicate scan, and (optionally) LinkedIn session check.
---

# /status [--linkedin]

1. `python3 scripts/track.py status`
2. `python3 scripts/track.py validate`
3. `python3 scripts/dedupe.py scan`
4. Report open setup items from `docs/runbook.md` that still apply (missing `profile/cv.pdf`, unanswered profile questions).
5. Only if `--linkedin` is passed: open `https://www.linkedin.com/feed/` with
   `playwright-cli -s=linkedin open ... --profile=.playwright/linkedin-profile`, snapshot, and report
   "authenticated" or "sign-in required" — then `playwright-cli -s=linkedin close`. Never read cookies.
