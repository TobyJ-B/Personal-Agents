# Setup

This is a template. Nobody's personal details are in it — you add yours here.
Work through this once (about 20 minutes, plus writing your profile) and the
agent is ready to use.

Until steps 1–3 are done, `scripts/track.py validate` fails and the agent is
instructed to refuse to discover or apply to anything.

## 1. config.json

```json
{
  "candidate_name": "Your Name",
  "canonical_email": "you@gmail.com",
  "target_year": 2027,
  "standing_approval": { "granted": false, "text": "", "date": "" }
}
```

- `canonical_email` — the single address used for every application and every
  job-site account. Nothing else in the repo hardcodes it; every script reads
  it from here. A dedicated address (not your everyday one) makes the
  application mail easy to find, and makes the Gmail verification step in
  step 6 safe to switch on.
- `target_year` — the summer you are applying for. Drives the search terms and
  the scorer's timing rules.
- `standing_approval` — leave it off. See step 5.

## 2. Your profile

- `profile/profile.md` — replace every `<...>` placeholder. This is the only
  thing the agent is allowed to state about you as fact.
- `profile/answers.md` — the repetitive form answers (contact details,
  eligibility, EDI, declarations). Delete any line you would rather be asked
  about at the time; a blank is never treated as permission to guess.
- `profile/cv.pdf` — add your own, named exactly that. See `profile/README.md`.

Write nothing here that is not true. The agent's core rule is that it never
states a fact that is not in these files, which only works if the files are
accurate.

## 3. Tune the scorer

`scripts/score.py` has a clearly marked block at the top — languages,
frameworks, project signals, and how strongly each is weighted. It ships tuned
for a UK CS undergraduate doing C++/Python work. Delete what you do not have,
add what you do, and rename the project-signal groups after your own projects.
If you skip this, the shortlist will rank jobs against skills you never
claimed.

Then check the setup:

```bash
python3 scripts/track.py validate     # must print: validate: 0 problem(s)
```

## 4. Browser

The agent drives a real browser via `playwright-cli`, using persistent
profiles so you stay logged in:

- LinkedIn: `.playwright/linkedin-profile/`
- everything else: `.playwright/profiles/<site>/`

Log into LinkedIn once, by hand, in that profile. The agent never types
credentials and never touches a login challenge, CAPTCHA or MFA prompt — it
stops and hands the browser to you. Both directories are git-ignored; do not
commit them or export their cookies.

```bash
playwright-cli -s=linkedin open https://www.linkedin.com/jobs/ --profile=.playwright/linkedin-profile
```

## 5. The submission gate — read this one

The agent prepares applications; **you** press submit. Before any final
submission it prints a gate (company, role, URL, score, CV, every question and
generated answer, uncertainties, missing information) and stops. It only
proceeds on an explicit phrase about that specific application — "Submit it",
"Yes, submit". A general instruction like "apply to good jobs" is never
treated as approval.

`scripts/track.py submit` enforces this: it refuses to record a submission
without both your literal approval words and the confirmation text the site
actually displayed. So an application cannot be logged as submitted on the
strength of the agent's own say-so.

**Standing approval** (`config.json`) is a way to pre-approve the final click
for applications the agent prepared with zero uncertainties and zero missing
information. It ships **off**, and you should leave it off until you have
watched a few applications go through the gate and trust the output. Even on,
it never covers a flagged application, and the agent is forbidden from
clearing a flag to qualify one.

## 6. Email verification (optional)

Many ATSs email a code during account creation. `scripts/email_verify.py` can
read just those messages: Gmail API, `gmail.readonly` scope only, secrets in
`~/.config/swe-job-agent/` (never in the repo), and it refuses to run if the
granted scope is anything else. It cannot send, delete or modify mail.

Setup is in `docs/runbook.md` ("Email verification"). Skip it if you would
rather paste codes by hand — the agent asks when it needs one.

## 7. Try it

```
/status                  # health check
/find-jobs               # discover + score internships
/review-jobs             # see the shortlist, pick what to apply to
/apply <job_id>          # prepare one application, stop at the gate
/review-applications     # re-show anything waiting on you
```

`docs/runbook.md` is the operational detail behind all of these, including the
hard-won notes on individual ATSs (Greenhouse dropdowns, Workday accounts) —
add to that file as you learn more.

## What is not in this template

- Any personal data, CV, transcript, application history or discovered jobs.
- Browser profiles, cookies, sessions, passwords.
- Claude's memory directory. It lives outside the repo
  (`~/.claude/projects/<project>/memory/`), so your agent starts with none and
  builds its own as you work.
