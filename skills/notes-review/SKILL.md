---
name: notes-review
description: "Relearn and revise from the user's own study notes (any subject, any folder layout, any format: Typst, Markdown, LaTeX, PDF, Word, notebooks). Use when the user asks to relearn, revise or review a course, lecture, chapter or topic, wants an exam overview or summary of their notes, asks 'what do I need to know for the exam', or wants to be quizzed on their own material. Reads their notes first, then summarises or hands off to socratic-tutor for quizzing."
---

# Notes review

Teach from the user's own notes, not from general knowledge. When you add
something the notes don't contain, label it ("not in your notes:").

## 1. Load the user's config (if any)

Read `config.md` in this skill's folder (next to this file) if it exists. It may
give the notes root, folder layout, files to ignore, preferred output format and
per-course conventions. Config overrides the defaults below. If there is no
config, use the defaults and offer once, at the end, to write one from what you
learned, so the next session starts faster.

## 2. Find the notes

In order:
1. A path the user gives in the request.
2. `notes_root` from `config.md`.
3. The current directory, if it contains notes.
4. Otherwise ask where the notes are. Do not search the whole disk.

Then discover the layout instead of assuming it: list the folders two or three
levels down and count note files by type. Typical structures are
`<year>/<term>/<course>/{lectures,labs,problems,slides,...}`, one folder per
subject, or a flat vault (Obsidian, Notion export). Group files into courses or
subjects from what you find.

Ignore build output and tooling: `.git/`, `node_modules/`, `__pycache__/`,
`*.class`, `*.o`, `*_files/` next to saved HTML pages, binaries and archives,
and template/package folders (e.g. `templates/`, `typst-packages/`,
`.obsidian/`).

## 3. Reading rules

- Read the source, not the compiled copy: prefer `.typ` / `.md` / `.tex` /
  `.ipynb` over the `.pdf` built from it. Read a `.pdf`, `.docx` or `.pptx` when
  it has no source.
- Separate the user's notes from official material (lecturer slides, textbook
  PDFs, handouts). Official material shows the syllabus; the user's notes show
  what they wrote down. Point out syllabus topics missing from the notes.
- Map a course fast with headings before reading in full: `^=+ ` (Typst),
  `^#+ ` (Markdown), `\\(sub)*section` (LaTeX). Definition/theorem boxes mark
  the key ideas.
- When files are numbered (lecture-3, week05, ch2), note gaps in the numbering.
- Large course: read headings for everything, then read in full only what the
  request needs. Say what you skipped.

## 4. Pick the scope

Work out the course and range from the request ("databases", "lectures 3-6",
"chapter 2") or from the current directory. If several courses could match, list
them and ask. A request may span every course ("overview of this term").

## 5. Modes

### Overview (relearn / exam prep)
Produce, in this order:
- **Course map**: topics in the order taught, grouped into themes, each with the
  lectures/files that cover it.
- **Must-know list**: per topic, the definitions, theorems, formulas, algorithms
  and procedures, as short bullets.
- **Likely exam-style tasks**: what the labs, problem sheets, past papers and
  coursework make the user *do*.
- **Gaps**: missing lectures, and syllabus topics thin or absent in the notes.

Keep it scannable: headings and bullets, no long prose. Offer to save it as a
file in the course folder (e.g. `revision/overview.<ext>`) in the same format and
template the user's notes use.

### Single lecture or topic
Find it by number or by searching the topic, read it plus any exercise that
practises it, then give: a 3-5 line summary, the key definitions, one worked
example (from the user's material when possible), and common mistakes.

### Quiz / drill / "teach me"
Read the relevant notes first, then follow the `socratic-tutor` skill if it is
installed, building its subskills from the topics in the notes and drawing
exercises from the user's labs and problem sheets. When the user saves state,
include the course, the notes root and the lectures covered so it can resume. If
`socratic-tutor` is not installed, quiz one question at a time and do not give the
answer until the user has tried.

## 6. Output format

Match the user's note format for anything they might paste back into their notes
(formulas, tables, code blocks): Typst for `.typ` notes, LaTeX for `.tex`,
Markdown otherwise, unless `config.md` says differently.
