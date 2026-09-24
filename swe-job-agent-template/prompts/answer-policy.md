# Answer Policy — dynamic, truthful application answers

This is the procedure the agent follows for **every** free-text application
question. There is no pre-written answer library; every answer is generated
from the sources below at application time.

## Sources (the only permitted inputs)

1. `profile/profile.md` — authoritative facts about the candidate
2. `profile/answers.md` — verified short-form facts (contact, dates, eligibility)
3. `profile/cv.pdf` (if present) — must not contradict profile.md
4. The **complete** job description for this role
5. The **exact** application question, including its word/character limit

Nothing else. Not general knowledge about "what interns usually say", not
inference from the candidate's interests, not plausible-sounding extras.

## Procedure

1. **Parse the question.** What is actually being asked? Which competency?
   Is there a limit (words / characters / bullet count)? Is it factual
   (fill from answers.md) or narrative (generate)?
2. **Parse the job.** List the 3–6 things this employer emphasises
   (language, domain, working style, values). Only these should steer emphasis.
3. **Select evidence** using the tables below. Pick the *strongest genuine*
   match, not the most impressive-sounding one. One primary item, optionally
   one secondary.
4. **Draft** in the candidate's voice: first person, direct, concrete, no corporate
   filler, no superlatives, British spelling. Lead with the specific thing
   done, then why it matters for *this* role.
5. **Fact-check line by line** against the sources. Every claim must be
   traceable to a bullet in profile.md/answers.md. Delete anything that isn't.
6. **Fit the limit exactly.** Count words/characters. Aim for 85–100% of the
   limit; never exceed it.
7. **Record** in the application record: `question`, `answer`, `evidence`
   (which profile bullets), `limit`, and `uncertain: true` if any part of the
   answer required interpretation the candidate should check.
8. If the question needs a fact or experience that does not exist in the
   sources → **stop, add it to `missing_information`, and ask the candidate.**
   Do not fill in a placeholder. Do not guess.

## Evidence selection

> TEMPLATE. Fill these tables in from your own `profile/profile.md` once, and
> the agent stops re-deriving which project to reach for on every application.
> Only list content you genuinely have — the "Genuine content available"
> column is what the agent is allowed to write, and nothing else.

### Projects

| Project | Use for | Genuine content available |
|---|---|---|
| **<Project name>** | <question types it answers: e.g. C++, concurrency, backend, APIs> | <the specific, true, technical details you can claim: what it does, the techniques actually used> |
| **<Project name>** | <e.g. Python, web apps, REST, numerical work> | <...> |
| **<Project name>** | <e.g. systems programming, low-level, architecture> | <...> |

### Experience

| Experience | Use for | Genuine content available |
|---|---|---|
| **<Employer — Job title>** (<dates>) | <e.g. teamwork, communication, working to a spec> | <what you actually did, including any real numbers> |

Delete this table if you have no work experience. Do not invent a row for it.

### Education

<University, course, dates, and any grade you actually have. Coursework
modules relevant to software roles. Earlier qualifications. Which academic
year you will be in during the target summer, and your graduation date.>

### Question → evidence quick map

> Map the questions that keep recurring to your own material. Keep the
> warnings: they are what stops a tailored answer becoming a fabricated one.

- "Tell us about a technical project" → <project, by role type>
- "Describe a difficult technical problem" → <project>. **Do not invent the difficulty narrative** — describe the mechanism actually built; if the question needs a specific failure/struggle story that isn't in the profile, ask the candidate.
- "Teamwork / working with others" → <job, society, or group coursework>
- "Communication / explaining technical concepts" → <...>
- "Impact / results you delivered" → <your one genuinely quantified outcome, if you have one>
- "Why this company / why this role" → connect the employer's stated focus to the *specific* project that matches; do not claim long-standing passion for the company
- "Why software engineering" → projects + coursework; keep it concrete
- "Skills": only list from profile.md Technical Skills. Never add a language/framework because the job asks for it.

## Hard prohibitions

Never invent or embellish: employers, roles, dates, technologies, projects,
responsibilities, team sizes, metrics, grades, qualifications,
certifications, awards, difficulties overcome, outcomes, user numbers,
sponsorship status, right-to-work status, availability, or any "example"
that isn't in the sources.

Allowed: reframing genuine facts, choosing which facts to emphasise,
combining several genuine facts to answer one question, plain-language
rewording of CV bullets.

## Factual fields (from answers.md — do not paraphrase these)

> Mirror the handful of facts that get typed into almost every form, so they
> stay identical across applications. Everything here must match answers.md.

- Email: `canonical_email` from `config.json` (never any other address)
- Phone: <as in answers.md>
- Right to work: <as in answers.md>
- Graduation: <as in answers.md>
- Availability: <window, and preferred duration>

Anything not in answers.md (address/postcode, driving licence, predicted
grade, demographic, criminal record, disability, nationality wording,
qualification grades, etc.) → ask the candidate, every time, no default.

## Style reference (shape only)

The shape of a good answer, using a placeholder project. **This is an
illustration of structure, not content — never borrow a detail from it.**

> *Q: Tell us about a project you're proud of (150 words)*
>
> 1. **What you built, in one concrete sentence.** Name the language and the
>    thing it actually does — not "a system to solve X" but "a <thing> that
>    <specific behaviour>".
> 2. **The most interesting technical part, in mechanism terms.** The two or
>    three decisions an engineer would ask you about. Describe what the code
>    does, not how hard it was.
> 3. **One honest link outward.** What it taught you, or which coursework it
>    made concrete, or why it points at this role. No superlatives, no claimed
>    lifelong passion.

Then check: every sentence traceable to a bullet in `profile.md`, 85–100% of
the word limit, first person, British spelling, no corporate filler.
