# Claude Code skills

Personal skills for Claude Code.

| Skill | What it does |
|---|---|
| `notes-review` | Relearn and revise from your own study notes (any folder layout; Typst, Markdown, LaTeX, PDF, Word, notebooks): course overviews, single-lecture summaries, and quizzing via `socratic-tutor`. |
| `socratic-tutor` | Structured Socratic tutoring with a 0-5 skill map, spaced review and a final assessment. From [janestreet/agent_skills](https://github.com/janestreet/agent_skills/tree/master/socratic-tutor) (MIT, see its `LICENSE.md`). |

## Install on a new machine

```bash
git clone git@github.com:TobyJ-B/Personal-Agents.git
mkdir -p ~/.claude/skills
cp -r Personal-Agents/skills/notes-review Personal-Agents/skills/socratic-tutor ~/.claude/skills/
```

Optionally, tell `notes-review` where your notes are and how they're laid out:

```bash
cp ~/.claude/skills/notes-review/config.example.md ~/.claude/skills/notes-review/config.md
```

Then edit `config.md`. Without it, the skill uses the current folder or asks.

Start a new Claude Code session afterwards so the skills load.
