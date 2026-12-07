---
description: Refactor through the whoWasThat pipeline (characterization tests → refactor → review; publish only with --release)
argument-hint: <what to restructure, or a gap id from PROJECT.md's backlog> [--release] [--yes]
---

Mode: **refactor**. No version bump unless the plan finds a user-visible change.

Goal: $ARGUMENTS

If the goal is a gap id from the convergence backlog in `.claude/pipeline/PROJECT.md` (e.g. `G2`),
the planner uses that gap as the request and, when done, the implementer ticks it off in
PROJECT.md.

Follow `.claude/pipeline/PIPELINE.md` exactly, as the orchestrator, with mode `refactor`.
The tester first writes characterization tests that PASS on the current code; behaviour must be
identical afterwards.
