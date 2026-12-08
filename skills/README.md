# Claude Code skills

Personal skills for Claude Code.

| Skill | What it does |
|---|---|
| `notes-review` | Relearn and revise from my university notes in `~/Documents/Notes`: course overviews, single-lecture summaries, and quizzing via `socratic-tutor`. |
| `socratic-tutor` | Structured Socratic tutoring with a 0-5 skill map, spaced review and a final assessment. From [janestreet/agent_skills](https://github.com/janestreet/agent_skills/tree/master/socratic-tutor) (MIT, see its `LICENSE.md`). |

## Install on a new machine

```bash
git clone git@github.com:TobyJ-B/Personal-Agents.git
mkdir -p ~/.claude/skills
cp -r Personal-Agents/skills/notes-review Personal-Agents/skills/socratic-tutor ~/.claude/skills/
```

Start a new Claude Code session afterwards so the skills load.
