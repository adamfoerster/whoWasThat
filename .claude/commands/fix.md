---
description: Fix a bug through the whoWasThat pipeline (root cause → regression test first → fix → review → publish)
argument-hint: <bug description, steps, logs> [--no-publish] [--yes]
---

Mode: **fix**. Version bump expected: PATCH.

Bug report: $ARGUMENTS

Follow `.claude/pipeline/PIPELINE.md` exactly, as the orchestrator, with mode `fix`.
The planner must name the root cause with file:line evidence, and the tester must deliver a
regression test that fails on the current code before anything is fixed.
