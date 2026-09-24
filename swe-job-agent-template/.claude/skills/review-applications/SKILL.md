---
name: review-applications
description: Re-display every application that is prepared or awaiting the candidate's approval, with its full submission gate, so the candidate can approve, edit, or reject. Read-only until the candidate decides.
---

# /review-applications [JOB_ID]

1. `python3 scripts/track.py status` for the overview.
2. For each record in `applications/prepared.json` (or just JOB_ID): `python3 scripts/track.py gate <id>`
   and show it verbatim.
3. For each, ask the candidate: approve / edit / reject / defer.
   - approve → follow the gate steps in `/apply` (open the browser session again, verify the form is still
     filled and unsubmitted, click submit, record confirmation with `track.py submit`).
   - edit → update via `track.py prepare --file`, re-run `track.py await`.
   - reject → `track.py reject <id> --reason "..."`.
4. Never submit anything from this command without the explicit per-application phrase.
