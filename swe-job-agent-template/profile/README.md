# profile/

Everything the agent knows about you lives in this directory. Nothing else in
the repo should contain your personal details.

| File | What to do |
|---|---|
| `profile.md` | Fill in the template. Authoritative facts about you. |
| `answers.md` | Fill in the template. Repeated form answers. |
| `cv.pdf` | **Add your own.** Not included in the template. |
| `transcript.pdf` | Optional; add if you have one and forms ask for it. |

## cv.pdf

The agent uploads `profile/cv.pdf` to application forms, so the file must be
named exactly that. Two rules:

1. The CV must show the same email address as `canonical_email` in
   `config.json`. `python3 scripts/track.py validate` checks this whenever
   `pdftotext` is installed, because a CV with a stale address quietly breaks
   every application it is attached to.
2. Its contents must agree with `profile.md`. The agent generates answers from
   `profile.md`, and an interviewer reads the CV — if they disagree, you get
   asked about something you never claimed.

If `cv.pdf` is absent the agent still works: it runs applications as a dry run
and records `cv: null` rather than pretending an upload happened.

Tailored variants belong in `output/tailored_cvs/` (git-ignored) and may only
re-order or re-emphasise facts that are already in `profile.md`.
