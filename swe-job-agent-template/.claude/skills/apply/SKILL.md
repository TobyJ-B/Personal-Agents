---
name: apply
description: Prepare one internship application end-to-end with Playwright — fill the form from the candidate's profile, generate truthful answers, attach the CV — then STOP at the human submission gate. Never clicks submit without explicit approval.
---

# /apply JOB_ID

Read first: `profile/profile.md`, `profile/answers.md`, `prompts/answer-policy.md` (skip any already in
context this session), and the **ATS notes** section of `docs/runbook.md` for the site in question
(`grep -n -A12 '^\*\*Greenhouse\|^\*\*Workday' docs/runbook.md`). Do not read the rest of the runbook unless something fails.

## Pre-flight
1. `python3 scripts/track.py show $ARGUMENTS` — the job must exist and not be rejected/submitted.
   `python3 scripts/dedupe.py check --url <job url>` must not report an existing application.
2. `python3 scripts/track.py discover $ARGUMENTS` (creates the application record).
3. Check `profile/cv.pdf` exists. If not, continue as a dry run and record `cv: null` — never say a CV was uploaded.

## Browser
4. Open the application URL in the right persistent profile:
   - LinkedIn Easy Apply: `playwright-cli -s=linkedin open <url> --profile=.playwright/linkedin-profile`
   - Anything else: `playwright-cli -s=<site> open <url> --profile=.playwright/profiles/<site>`
   Snapshot with `python3 scripts/snap.py -s <site>` (never raw `snapshot`); work from refs, not CSS selectors.
   Drive the form with `scripts/pw.py` (one silent call per action, no snapshot needed in between):
   `pw.py -s <site> fill REF="v" ...`, `pw.py -s <site> selects REF="Option|filter" ...` (dropdowns -
   always this; never press Enter inside a form - on Greenhouse it submits and corrupts validation state, forcing a reload), `pw.py -s <site> options REF` to see choices, `pw.py -s <site> upload REF file`,
   `pw.py -s <site> chars REF CODE` for one-box-per-character codes, and `pw.py -s <site> values` to verify a
   page (shows every field's value and any invalid/required flags) before continuing.
5. If the site requires an account: check `accounts/accounts.json`. If none, ask the candidate before creating one.
   Use only the canonical address (`canonical_email` in `config.json`). The candidate types the password. If email verification is needed, run
   `python3 scripts/email_verify.py find --from <site domain> --minutes 15` and follow the extracted link
   only if it clearly belongs to that site; if the script is not authorised or finds nothing, ask the candidate for the link/code. Any CAPTCHA/MFA/identity check → stop, ask the candidate.
6. Read the **entire** job description and every form page before filling anything.

## Filling
7. Factual fields: only from `profile/answers.md`. Anything not there (address, licence, predicted grade,
   demographics, criminal record, disability, nationality wording…) → leave blank, add to
   `missing_information`, and ask the candidate.
8. Free-text questions: follow `prompts/answer-policy.md` exactly. Record each as
   `{question, answer, evidence, limit, uncertain}`.
9. Upload `profile/cv.pdf` where a CV is requested (or a tailored copy from `output/tailored_cvs/` if you made one —
   it must contain only profile.md facts).
10. Save the record: write the answers/cv/uncertainties/missing_information to a scratch JSON and run
    `python3 scripts/track.py prepare $ARGUMENTS --file <scratch>.json`.

## Gate — mandatory
11. Advance to the last page *before* the final Submit/Send button. Take a snapshot to confirm nothing was submitted.
12. `python3 scripts/track.py await $ARGUMENTS` and show its output to the candidate verbatim
    (Company, Role, Location, URL, Match score, CV, questions, answers, uncertainties, missing information).
13. **STOP.** Do nothing else until the candidate replies.
    - Explicit approval for this application ("Submit it", "Apply", "Yes, submit", "Submit this application")
      → click the final submit, snapshot the confirmation page, then
      `python3 scripts/track.py submit $ARGUMENTS --approval-text "<the candidate's words>" --confirmation "<text on page>" [--reference R]`.
    - Edits requested → apply them, re-run `prepare` and `await`, stop again.
    - Anything else, or a general instruction like "apply to the good ones" → not approval. Ask.
14. Never record a submission the site did not confirm.
