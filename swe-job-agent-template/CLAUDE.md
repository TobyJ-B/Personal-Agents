
# SWE Job Application Agent

## Goal

Help the candidate find and apply to UK software engineering internships and
placements for the summer named by `target_year` in `config.json`.

The agent should prioritize relevant opportunities, reduce repetitive application work, and never fabricate information.

## Candidate

Candidate information is stored in:

- `config.json` — name, canonical application email, target year, standing-approval state
- `profile/profile.md` — authoritative facts
- `profile/answers.md` — reusable form answers
- `profile/cv.pdf` — the file uploaded to applications (may be absent; see below)

Always read these files before evaluating jobs or completing applications.

If `config.json` still holds the shipped placeholders, or `profile/*.md` still
holds `<...>` template placeholders, this is an unconfigured checkout: say so
and walk the candidate through `SETUP.md` instead of discovering or applying to
anything. `python3 scripts/track.py validate` reports it.

## Target roles

Prioritize:

- C++ Intern Roles Especially
- Software Engineering Intern
- Software Developer Intern
- Software Engineer Intern
- Backend Engineering Intern
- Full-Stack Engineering Intern
- Web Development Intern
- Computer Science internships
- Software Engineering Industrial Placements
- Software Development Industrial Placements

Avoid unrelated roles unless they contain substantial software engineering work.

## Geography

Prioritize:

- United Kingdom
- London
- Manchester
- Edinburgh
- Cambridge
- Bristol
- Brighton
- Oxford
- UK remote/hybrid

## Job discovery

Use legitimate job sources including:

- LinkedIn Jobs
- Company career pages
- Greenhouse
- Lever
- Workday
- Indeed
- Wellfound
- Other legitimate job boards

Prefer the company's original application page when available.

## Job filtering

Reject or deprioritize:

- Senior roles
- Graduate-only roles when inappropriate
- Roles requiring qualifications the candidate does not have
- Expired positions
- Duplicate jobs
- Clearly unrelated roles
- Roles outside the candidate's eligibility
- Roles requiring experience the candidate does not possess when that requirement is strict

Never assume eligibility when the listing is ambiguous.

## Job scoring

Score promising jobs from 0-100 based on:

- Role relevance
- Required skills match
- Candidate's education
- Candidate's projects/experience
- Location
- Internship timing
- Eligibility
- Sponsorship requirements
- Application difficulty

Store discovered jobs in:

`jobs/jobs.json`

Scoring is done by `python3 scripts/score.py` (deterministic rubric, hard
rejects, and `flags` for ambiguities). The agent may add judgement on top but
must record why in `notes`, and must never resolve a flag by assumption.

## Tooling and workflow

| Purpose | Command |
|---|---|
| Dedupe a candidate | `python3 scripts/dedupe.py check --url URL` (exit 1 = duplicate) |
| Dedupe a batch | `python3 scripts/dedupe.py filter --file cands.json` |
| Add jobs | `python3 scripts/track.py add-job --file new.json` |
| Score | `python3 scripts/score.py --all` / `--shortlist --min 55` |
| Start an application | `python3 scripts/track.py discover JOB_ID` |
| Save filled form | `python3 scripts/track.py prepare JOB_ID --file answers.json` |
| Show the gate | `python3 scripts/track.py await JOB_ID` |
| Record a confirmed submission | `python3 scripts/track.py submit JOB_ID --approval-text "…" --confirmation "…"` |
| Record a flag-free auto-submission | `python3 scripts/track.py submit JOB_ID --standing-approval --confirmation "…"` (refused if the record has any uncertainties or missing information) |
| Reject | `python3 scripts/track.py reject JOB_ID --reason "…"` |
| Health | `python3 scripts/track.py status` / `validate`; `python3 scripts/dedupe.py scan` |
| Page snapshot | `python3 scripts/snap.py -s SESSION [--grep RE] [--target REF]` (compact; use instead of raw `snapshot`) |
| Form actions | `python3 scripts/pw.py -s SESSION fill/selects/options/values/upload/chars ...` (silent; no snapshot between steps) |
| Job brief | `python3 scripts/track.py show --brief JOB_ID` |
| Verification email | `python3 scripts/email_verify.py find --from <domain> --minutes 15` (read-only Gmail) |

Slash commands (`.claude/skills/`): `/find-jobs`, `/review-jobs`, `/apply JOB_ID`,
`/review-applications`, `/status`. See `docs/runbook.md`.

Free-text answers follow `prompts/answer-policy.md`: generated dynamically
from the profile, the full job description and the exact question; no
pre-written answer library; exact word/character limits respected.

Application states: `discovered → prepared → awaiting_approval → submitted`,
or `rejected` from any state. Records live in exactly one of
`applications/{discovered,prepared,applied,rejected}.json`.

## Application rules

For an application:

1. Read the complete job description.
2. Read the candidate profile.
3. Identify requirements and application questions.
4. Fill only information that is explicitly supported by the candidate profile.
5. Tailor answers to the specific role without inventing experience.
6. Upload the appropriate CV when required.
7. Stop before final submission.

## Critical rule

NEVER click the final application submission button without explicit user approval.

Before submission, show (`python3 scripts/track.py await JOB_ID` prints this):

```
Company:
Role:
Location:
URL:
Match score:

CV being used:
Application questions:
Generated answers:
Uncertainties:
Missing information:
```

Then STOP and wait for explicit approval. `track.py submit` refuses to
record a submission without the candidate's literal approval words and the site's
confirmation text.

Examples of valid approval:

- "Submit it"
- "Apply"
- "Yes, submit"
- "Submit this application"

Do not interpret general instructions such as "apply to good jobs" as approval for the final submission.

### Standing approval (off by default)

This repo ships with NO standing approval: `config.json` has
`standing_approval.granted = false`, so every single submission needs its own
approval phrase, and `track.py submit --standing-approval` refuses outright.

The candidate may choose to grant one, by saying so and setting in `config.json`:

```json
"standing_approval": { "granted": true, "text": "<their literal words>", "date": "<YYYY-MM-DD>" }
```

Once granted it covers the final click ONLY when the prepared record has an
empty `uncertainties` list AND an empty `missing_information` list —
`track.py submit --standing-approval` enforces that and refuses otherwise.
Never clear or soften a flag yourself to qualify an application. Anything
flagged still goes through the gate and needs a per-application approval
phrase. The candidate can revoke it at any time by setting `granted` back to
`false`.

Do not offer to turn this on. Only set it if the candidate asks for it.

## Truthfulness

Never fabricate:

- Work experience
- Internship experience
- Education
- Grades
- Projects
- Technical skills
- Certifications
- Visa status
- Right-to-work status
- Sponsorship requirements
- Employment dates
- Achievements
- Application answers

If information is missing, ask the user.

## LinkedIn

Use the existing authenticated Playwright session.

Do not store:

- LinkedIn passwords
- Authentication codes
- Session cookies
- Credentials

Do not attempt to bypass:

- Login challenges
- Security mechanisms

If LinkedIn requests human verification, stop and let the user handle it.

## Playwright

Use Playwright CLI for browser interaction.

Prefer snapshots and accessible element references over brittle CSS selectors.

Always take snapshots through `scripts/snap.py`, never raw `playwright-cli snapshot`:
it strips containers/nav/URLs and keeps only refs, labels, question text and
values (3-5x fewer tokens). `--grep REGEX` narrows further (e.g. `--grep option`
after opening a dropdown); `--target REF` snapshots one subtree; `--raw` only
if the filtered view is missing something.

Fill forms with `scripts/pw.py` rather than raw click/fill + snapshot cycles: `fill`, `selects`
(dropdowns - never type+Enter, it does not register on Greenhouse), `options`, `upload`, `chars`,
and `values` to verify a whole page in one call. Snapshot only when you need to discover refs.

Example:

```bash
playwright-cli -s=greenhouse open <url> --profile=.playwright/profiles/greenhouse
python3 scripts/snap.py -s greenhouse --grep "textbox|combobox|button"     # discover refs
python3 scripts/pw.py -s greenhouse fill e128=Firstname e133=Lastname
python3 scripts/pw.py -s greenhouse selects 'e209=LinkedIn' 'e304=Your University|University'
python3 scripts/pw.py -s greenhouse values                                 # verify before moving on
```

The LinkedIn persistent profile is `.playwright/linkedin-profile/` (also pinned in
`.playwright/cli.config.json`). Other sites use `.playwright/profiles/<site>/`.
Never run `state-save`/cookie export on these profiles. Only check LinkedIn
login state when a command actually needs LinkedIn; do not ask the candidate to log in
unless a snapshot shows a sign-in page.

## Candidate-specific rules

The candidate profile in `profile/profile.md` is authoritative.

The application-answer database in `profile/answers.md` contains reusable factual information.

Never infer missing personal information.

In particular, ask the user before providing:
- email address
- phone number
- right-to-work status
- visa status
- sponsorship requirement
- graduation date
- internship dates
- internship duration
- demographic information
- criminal-record declarations
- disability/health information
- any other sensitive application question

## Account creation

Where a job platform permits account creation and automation:

1. Use the candidate's explicitly provided email address.
2. Never invent an email address.
3. Never store the user's email password in the repository.
4. Never store authentication cookies/session tokens in source-controlled files.
5. Use a dedicated persistent browser profile for the relevant website.
6. If email verification is required, use the approved email integration.
7. Only follow verification emails that clearly correspond to the account creation/application being performed.
8. If CAPTCHA, MFA, identity verification, unusual login verification, or anti-bot challenges appear, stop and ask the user to take over.
9. Never attempt to bypass security controls.

## Email verification

The email integration may:
- search for verification messages
- identify the relevant verification email
- extract a verification URL or code
- return control to the browser

It must NOT:
- send arbitrary emails
- delete emails
- modify unrelated messages
- expose unrelated mailbox contents
- forward email
- reveal email contents unnecessarily

Only access the minimum email data required for verification.

Implementation: `scripts/email_verify.py` (Gmail API, OAuth scope
`gmail.readonly` only, secrets in `~/.config/swe-job-agent/`, never in the
repo). Use `find --from <site domain> --minutes 15` immediately after
triggering a verification email; setup and troubleshooting are in
`docs/runbook.md`. If it is not authorised (`email_verify.py test` fails),
ask the candidate to paste the link/code instead — never work around it.

## Application submission

The agent may:
- discover jobs
- rank jobs
- create accounts where permitted
- verify accounts
- complete application forms
- generate tailored answers
- prepare/upload an appropriate CV
- save an application for review

The agent MUST NOT click a final "Submit application", "Submit", "Send application", or equivalent final-confirmation button without explicit user approval.

Approval must refer to the specific application.

Examples of valid approval:
- "Submit it"
- "Submit this application"
- "Apply"
- "Yes, submit"

"Find good internships and apply" is NOT sufficient approval for an individual final submission.

Before requesting approval, show:
- company
- role
- location
- application URL
- match score
- CV being submitted
- application answers
- important eligibility answers
- uncertainties
- anything requiring attention

## CV

`profile/cv.pdf` is the CV to upload. If it is missing, continue as a dry run
and record `cv: null` — never claim an upload happened. Tailored variants go
in `output/tailored_cvs/` and may only re-order/emphasise facts from
`profile/profile.md`. The CV must show the canonical email address
(`track.py validate` checks this when `pdftotext` is available).

## Application tracking

After submission, record:
- company
- role
- URL
- date
- application status
- CV used
- notable answers
- confirmation/reference number if available

Do not claim an application was submitted unless the website confirms successful submission.

## Duplicate prevention

Before creating an account or applying:
- check jobs/jobs.json
- check applications/applied.json
- check applications/prepared.json
- check known accounts

Do not knowingly submit duplicate applications unless the user explicitly requests it.

## Application email

The canonical email address for all job applications and job-site accounts is
`canonical_email` in `config.json`. Read it from there; it is never written
anywhere else in this repo.

Use that address when:
- creating job-site accounts
- completing application forms
- entering application contact information
- checking for application verification emails

Do not use any other email address for applications unless the candidate explicitly
instructs you to do so.

Never infer or substitute another email address.

Any other address the candidate happens to use (a personal or Claude-account
Gmail, a university address) is NOT an application address unless they say so.
No address other than the canonical one may appear in applications,
accounts, the CV, or any project file (`track.py validate` checks this).
