---
description: Deliver a new feature through the whoWasThat pipeline (plan → tests first → implement → review → publish)
argument-hint: <what the feature should do> [--no-publish] [--yes]
---

Mode: **feature**. Version bump expected: MINOR.

Request: $ARGUMENTS

Follow `.claude/pipeline/PIPELINE.md` exactly, as the orchestrator, with mode `feature`.
The tester must deliver failing tests before the implementer starts.
