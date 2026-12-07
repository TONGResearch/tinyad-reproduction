# AI assistance

Two AI assistants help with this repository. The author decides what is done,
reviews every change, runs every command whose output is committed, and makes
every commit.

| Assistant | Used for |
| --- | --- |
| Claude (Anthropic, via Claude Code) | Reading the paper and drafting `docs/paper-facts.md`; drafting documentation, the study configuration and the readiness check |
| Codex (OpenAI) | Drafting data-provenance scripts and their tests |

- **Numbers**: every value this repository reports is produced by a script in
  this repository and written under `results/`. Values quoted from the paper are
  labelled as paper values.
- **Outputs**: committed outputs come from the author's own runs. Trial runs by
  an assistant are not committed.
- **Accountability**: the author has run, and can explain, every script that
  produces a committed result.
- **History**: one logical step per commit; each commit body says why.

This file is updated whenever the division of work changes.
