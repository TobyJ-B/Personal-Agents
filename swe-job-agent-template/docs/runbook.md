# Runbook — swe-job-agent

Operational guide for finding and applying to UK summer software
engineering internships with Claude Code + Playwright CLI.

## Layout

```
CLAUDE.md                  rules the agent must follow (read every session)
profile/profile.md         authoritative candidate facts
profile/answers.md         verified short-form answers (contact, dates, eligibility)
profile/cv.pdf             CV to upload (present; must show the canonical email)
prompts/answer-policy.md   how free-text answers are generated
jobs/jobs.json             every job seen, with score + status
applications/*.json        one file per application state
accounts/accounts.json     job-site accounts (email + site only - never passwords)
scripts/common.py          paths, normalisation, stable IDs
scripts/dedupe.py          duplicate detection across all data files
scripts/score.py           deterministic 0-100 rubric + hard rejects + flags
scripts/track.py           application state machine + human submission gate
scripts/email_verify.py    read-only Gmail verification-link/code reader (OAuth, gmail.readonly)
scripts/snap.py            compact playwright-cli snapshot (refs + labels only; --grep/--target/--raw)
scripts/pw.py              silent form helpers: fill / selects / options / values / upload / chars
schemas/*.schema.json      record shapes
.playwright/cli.config.json   playwright-cli config (pins the LinkedIn profile dir)
.playwright/linkedin-profile/ persistent Chromium profile (git-ignored)
output/tailored_cvs/       generated CV variants (git-ignored)
```

## Slash commands (Claude Code skills in `.claude/skills/`)

| Command | What it does | External actions? |
|---|---|---|
| `/find-jobs [query]` | Search LinkedIn (then other boards) for matching internships, dedupe, score, add to `jobs.json` | Browses job boards. No accounts, no applications. |
| `/review-jobs [--min N]` | Show the shortlist with scores, flags and reject reasons; let the candidate pick | None |
| `/apply JOB_ID` | Open the application, fill it from the profile, generate answers, upload CV, **stop at the gate** | Browses + fills forms. Never submits. |
| `/review-applications` | Re-display every application awaiting approval | None |
| `/status` | Counts, CV presence, LinkedIn session health | None |

Submission only happens when the candidate answers a gate with an explicit phrase
("Submit it", "Apply", "Yes, submit", "Submit this application") and the
agent then clicks submit *for that one application* and records the site's
confirmation with `track.py submit`.

## Job lifecycle

```
/find-jobs   ->  jobs.json      status: new -> scored | rejected
/review-jobs ->  the candidate picks     status: shortlisted
/apply       ->  track.py discover  -> applications/discovered.json
                 track.py prepare   -> applications/prepared.json   (prepared)
                 track.py await     -> gate printed                  (awaiting_approval)
   The candidate: "Submit it"
                 agent clicks submit, reads confirmation
                 track.py submit --approval-text "Submit it" --confirmation "..." -> applied.json
   otherwise     track.py reject --reason "..."                     -> rejected.json
```

`track.py submit` refuses without both the literal approval text and the
site's confirmation text. `track.py validate` checks invariants (one state
file per application, no submitted record without approval, no secrets in
JSON, no non-canonical email).

## Playwright / LinkedIn session

The LinkedIn browser profile lives at `.playwright/linkedin-profile/` and is
pinned in `.playwright/cli.config.json` (`browser.userDataDir`). Belt and
braces: always pass the profile explicitly too.

```bash
# open LinkedIn in the persistent profile, named session "linkedin"
playwright-cli -s=linkedin open https://www.linkedin.com/feed/ --profile=.playwright/linkedin-profile
python3 scripts/snap.py -s linkedin        # compact snapshot (use instead of `playwright-cli snapshot`)
```

- If the snapshot shows the feed / "Jobs" nav → authenticated, carry on.
- If it shows "Sign in" → the session is genuinely unauthenticated. The agent
  stops and asks the candidate to log in **in that browser window**. The agent never
  types LinkedIn credentials and never handles 2FA, CAPTCHA, "verify it's
  you", or phone/email challenges.
- Cookies/tokens are never read out of the profile and never copied into
  the repo. `playwright-cli state-save` must not be used for LinkedIn.
- Do not check LinkedIn session state on every command — only when
  `/find-jobs` or `/apply` actually needs LinkedIn.

Other sites (Greenhouse, Lever, Workday, company ATSs) use their own
persistent profiles under `.playwright/profiles/<site>/` (git-ignored) with
session names like `-s=greenhouse`.

Playwright snapshots and console logs are written to `.playwright-cli/`
(git-ignored). Prefer `scripts/snap.py` + element refs over CSS selectors;
raw `playwright-cli snapshot` costs 3-5x more tokens for the same refs.

## Accounts

`accounts/accounts.json` records *which* sites have an account:

```json
{ "site": "greenhouse", "login_url": "...", "email": "<the canonical address>",
  "created": "2026-09-20", "profile_dir": ".playwright/profiles/greenhouse", "notes": "" }
```

Passwords are chosen by the candidate and stored in the candidate's password manager, never in
this repo. The agent asks the candidate to type the password into the browser when a
site needs it.

## Email verification (`scripts/email_verify.py`)

Account creation on most ATSs sends a verification link/code to the
canonical address (`canonical_email` in `config.json`). `scripts/email_verify.py`
reads it with the least privilege Google offers:

- Gmail REST API only, standard library only (no packages to install)
- OAuth 2.0 desktop ("installed app") flow with PKCE and a loopback redirect;
  scope **`https://www.googleapis.com/auth/gmail.readonly`** and nothing else —
  the script refuses to run if the granted scope is anything different
- First run opens Google's normal consent page; the candidate signs in and approves by
  hand. Google login and MFA are never automated.
- The script checks the authorised mailbox is the canonical address and
  discards the token if it is not.
- Secrets live in `~/.config/swe-job-agent/` (dir 700, files 600), never in
  the repo. Tokens, auth codes and client secrets are never printed.
- `find` runs one narrow query (`to:<canonical> after:<N minutes ago>
  from:(ATS senders) subject:(verify/confirm/activate/…)`), fetches the
  newest match and prints only sender, subject, date and the extracted
  URL(s)/code(s). Message bodies are not printed.
- It cannot send, delete, label, forward or modify mail — the token has no
  such rights.

### One-time setup (≈10 minutes, done by the candidate)

1. Go to <https://console.cloud.google.com/> signed in as the canonical
   application address (`canonical_email` in `config.json`).
   Create a project (e.g. `swe-job-agent`).
2. **APIs & Services → Library** → enable **Gmail API**.
3. **APIs & Services → OAuth consent screen** → User type **External** →
   app name `swe-job-agent`, support/developer email = the canonical address.
   Scopes: add only `.../auth/gmail.readonly`. Publishing status: leave in
   **Testing** and add the canonical address under **Test users**.
4. **APIs & Services → Credentials → Create credentials → OAuth client ID** →
   Application type **Desktop app**. Download the JSON.
5. Save it as `~/.config/swe-job-agent/gmail_client_secret.json`:
   ```bash
   mkdir -p ~/.config/swe-job-agent && chmod 700 ~/.config/swe-job-agent
   mv ~/Downloads/client_secret_*.json ~/.config/swe-job-agent/gmail_client_secret.json
   chmod 600 ~/.config/swe-job-agent/gmail_client_secret.json
   ```
6. Authorise (opens a browser; approve read-only access as the canonical account):
   ```bash
   python3 scripts/email_verify.py auth
   ```
7. Verify — this fetches no message content:
   ```bash
   python3 scripts/email_verify.py test
   ```

### Day-to-day use

```bash
python3 scripts/email_verify.py find --from greenhouse.io --minutes 15          # newest verification mail → URL/code
python3 scripts/email_verify.py find --subject "verify" --dry-run               # headers only, no bodies
python3 scripts/email_verify.py find --json                                     # machine-readable
python3 scripts/email_verify.py revoke                                          # revoke + delete the token
```

The agent only calls `find` right after it has triggered a verification
email itself, with a sender hint for that site and a short window, and only
follows a link that clearly belongs to that site. Anything else → ask the candidate.

### Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `missing …/gmail_client_secret.json` | Step 4–5 not done, or file named differently |
| `OAuth client must be of type 'Desktop app'` | Wrong client type in Console; create a Desktop-app client |
| Consent page says **access_denied / app not verified** | Add the canonical address as a *Test user* on the consent screen |
| `invalid_grant` on `find`/`test` | Refresh token expired (apps in *Testing* expire tokens after 7 days) or revoked → `revoke` then `auth` |
| `authorised mailbox is X, not <the canonical address>` | You approved with the wrong Google account; the token was discarded — re-run `auth` and pick the canonical account |
| `token scope is […]; only gmail.readonly is permitted` | Extra scopes were granted; `revoke`, then `auth` and approve only the read-only scope |
| Browser doesn't open | Use `auth --no-browser` and paste the printed URL; the redirect goes to `127.0.0.1:<port>` on this machine, so approve from the same machine |
| `timed out waiting for authorisation` | The consent wasn't completed within 5 minutes; re-run `auth` |
| `0 matching message(s)` | Widen `--minutes`, drop the `--from`/`--subject` hint, or check the mail went to the canonical address (not another one) |
| `(no verification link or code found)` | Mail matched but has no recognisable link; the agent asks the candidate to paste it |

## CV

- `profile/cv.pdf` is the file uploaded to applications. It is **not** shipped
  with this template — add your own (see `profile/README.md`). Its header must
  show the canonical address; `track.py validate` fails while it shows any
  other, because a stale address silently breaks every application it is
  attached to.
- If it is ever missing, dry runs use `profile/profile.md` and the gate shows
  `CV being used: NONE`. The agent never claims an upload happened.
- Tailored variants go in `output/tailored_cvs/<company>-<role>.pdf` and
  contain only facts from profile.md, re-ordered/emphasised.

## Verification commands

```bash
python3 scripts/track.py validate        # data invariants + no secrets/old email
python3 scripts/dedupe.py scan           # duplicate records
python3 scripts/score.py --shortlist     # what's worth applying to
python3 scripts/track.py status          # counts + CV presence
python3 -m py_compile scripts/*.py       # syntax
CANON=$(python3 -c 'import json; print(json.load(open("config.json"))["canonical_email"])')
grep -rIn -E "[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}" --exclude-dir=.playwright --exclude-dir=.playwright-cli --exclude-dir=.git . | grep -v "$CANON" ; echo "(should be empty apart from docs/examples)"
git status --ignored | grep -E "linkedin-profile|\.env|token|credential"   # ignored, not tracked
```

## Setup checklist (new checkout)

See `SETUP.md` for the full walkthrough. In short:

1. Fill in `config.json` (name, canonical application email, target year).
2. Fill in `profile/profile.md` and `profile/answers.md`; add `profile/cv.pdf`.
3. Tune the candidate-facts block at the top of `scripts/score.py` to your own
   languages and projects.
4. `python3 scripts/track.py validate` — must report 0 problems.
5. Log into LinkedIn once, by hand, in the persistent browser profile
   (`/status --linkedin` re-checks it afterwards).
6. Optional: complete the Gmail read-only setup above and run
   `python3 scripts/email_verify.py test`. Without it, paste verification
   links/codes by hand when asked.
7. Decide whether you want 12-month placements as well as ~10-week summer
   internships; `score.py` currently *flags* placements and caps their timing
   score.

## ATS notes (learned the hard way — keep adding to this)

**Greenhouse (job-boards.greenhouse.io)**
- No account needed. React-select dropdowns: `fill` + Enter *displays* a value but does not
  register it - the submit then fails with "This field is required" on every such field and
  the form state cannot be repaired; reload and refill. Always use
  `pw.py selects REF="Option|filter"` (it clicks the real option element).
- On submit, Greenhouse emails an 8-character security code (from `us.greenhouse-mail.io`,
  subject "Security code for your application to <Company>") and shows eight one-char boxes;
  `email_verify.py find --from greenhouse --anywhere --all` prints it; enter with
  `pw.py chars <first-box-ref> CODE`.
- The phone "Country" combobox is the dialling code (`United Kingdom +44`).

**Workday (*.myworkdayjobs.com)**
- Account required; verification email can take ~10 minutes (subject "Verify your candidate
  account"). 6-7 steps: Account -> My Information -> My Experience -> Application Questions ->
  Voluntary Disclosures -> Review -> Submit. Search-combos (university, field of study, "how did
  you hear") need `fill` then Enter to open results, then click the option. Degree list has no
  BSc - use "B.S."; field "Computer and Information Science". Barclays: one application per season.
