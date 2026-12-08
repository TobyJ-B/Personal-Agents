---
name: notes-review
description: "Relearn and revise from the user's own university notes in ~/Documents/Notes (any course, any semester). Use when the user asks to relearn, revise or review a course, lecture or topic, wants an exam overview or summary of their notes, asks 'what do I need to know for the exam', or wants to be quizzed on their course material. Reads their notes first, then summarises or hands off to socratic-tutor for quizzing."
---

# Notes review

Teach from the user's own notes, not from general knowledge. When you add
something the notes don't contain, label it ("not in your notes:").

## Where the notes are

Root: `~/Documents/Notes/`

    Year2 Classes/<Semester>/<Course>/
        lectures/   the user's own Typst lecture notes (.typ, with compiled .pdf)
        Labs/       lab write-ups (.typ/.pdf) and lab code
        Problems/   problem sheets and the user's solutions
        Assignment(s)/, coursework/   coursework
        slides/, Slides/   lecturer slide PDFs (no .typ)
        Cheat Sheets/      reference PDFs

New years, semesters and courses get added over time, so always discover the
layout instead of assuming it:

    ls ~/Documents/Notes/*Classes*/*/

Ignore: `~/Documents/Notes/typst-packages/` and `~/Documents/Notes/formats/`
(templates and the user's Typst `notes` package, not course content), any
`*_files/` folders next to saved HTML pages, `.jar` files and simulator folders
(e.g. `rars1_6/`), and compiled build output (`.class`).

## Reading rules

- Prefer `.typ` over its matching `.pdf`: same content, cheaper to read.
- Read a `.pdf` when it has no `.typ` (e.g. lecturer slides, later lectures).
- Lecturer slides are the official syllabus; the user's `.typ` notes show what
  they actually wrote down. Compare them, and point out topics in the slides that
  the notes miss.
- To map a course quickly, grep headings: `grep -E '^=+ ' <course>/lectures/*.typ`.
  `#definition(...)` blocks mark the key definitions.
- Note gaps in lecture numbering and say which lectures are missing.

## Pick the course and scope

Work out the course from the request ("compilers", "algorithms", "databases",
"data science") or from the current directory if it is inside a course folder.
If it is still ambiguous, list the courses found and ask which one. A request may
also span every course ("overview of everything this semester").

## Modes

### 1. Course overview (relearn / exam prep)
1. Read every lecture's headings, then the lectures in full, plus the slides.
2. Produce, in this order:
   - **Course map**: topics in the order taught, grouped into the big themes,
     each with the lecture numbers that cover it.
   - **Must-know list**: per topic, the definitions, theorems, algorithms and
     procedures, as short bullets.
   - **Likely exam-style tasks**: what labs, problem sheets and coursework make
     the user *do*.
   - **Gaps**: missing lectures, and slide topics thin or absent in the notes.
3. Keep it scannable: headings and bullets, no long prose.
4. Offer to save it as `<course>/revision/overview.typ`, with the same
   `#import "@local/notes:0.1.0": *` setup the lecture files use.

### 2. Single lecture or topic
1. Find it by lecture number, or grep the topic across the course folder.
2. Read it, plus any lab or problem sheet that practises it.
3. Give a 3-5 line summary, the key definitions, one worked example (from the
   notes, labs or problem sheets when possible) and common mistakes.

### 3. Quiz / drill / "teach me"
Read the relevant notes first, then follow the `socratic-tutor` skill, building
its subskills from the topics in the notes. Draw practical exercises from the
user's labs and problem sheets. When the user saves state, include the course and
the lectures covered so it can resume later.

## Course-specific conventions

- **Compilers & Computer Architecture**: RISC-V code generation exercises may use
  only `sp`, `fp`, `a0`, `t1`, `t2`, `x0`. Globals are `_g_<name>`, loaded with
  `la`. `argn` is at `-4n(fp)`. Every push has a matching pop, so `sp` ends where
  it started.
- All courses: the user writes notes in Typst, so give formulas, tables and code
  blocks in Typst syntax.
