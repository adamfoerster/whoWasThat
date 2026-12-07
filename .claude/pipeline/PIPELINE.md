# whoWasThat orchestrator — pipeline procedure

Followed by `/feature`, `/fix` and `/refactor`. **You (the main session) are the orchestrator.**
You do not write code or tests yourself: you delegate each step to its subagent with the Agent
tool (`subagent_type`: `planner`, `tester`, `implementer`, `reviewer`, `publisher`), check its
hand-off file, and decide what runs next.

## 0. Set up
1. Parse the arguments: the request text, plus flags `--no-publish`, `--release` (refactor only),
   `--yes` (skip the plan checkpoint).
2. Slug: `YYYYMMDD-<mode>-<3-5 kebab words>`. Create `.claude/work/<slug>/`.
3. `git status --porcelain`. If the tree has changes not made by this pipeline, tell the owner and
   ask whether to continue on top of them (the reviewer would otherwise review them too).
4. Create a task list: plan → tests → implement → review → publish.

## 1. Plan
Agent `planner` with: mode, the request verbatim, the work folder.
- `BLOCKED:` in plan.md → stop, show the reason.
- Open questions, Risk = high, Bump = MAJOR, a new dependency or a destructive migration → show
  the plan summary and ask the owner before going on. Otherwise show a 5-line summary and
  continue (`--yes` skips any wait).

## 2. Tests first
Agent `tester` with the work folder.
- feature/fix must come back `RED as expected`; refactor must come back `GREEN (characterization)`.
- `PROBLEM:` → send it back to `tester` once; still a problem → stop and report.
- The database is unreachable (MySQL/.env) → stop and tell the owner; do not continue untested.

## 3. Implement
Agent `implementer` with the work folder.
- `TEST DISPUTE:` → give it to `tester`; if it agrees it fixes the test, else ask the owner. Then
  call `implementer` again.
- `BLOCKED:` → stop and report.

## 4. Review loop (max 3 rounds)
Agent `reviewer` with the work folder and the round number.
- `APPROVED` → step 5. `CHANGES_REQUESTED` → `implementer`, then `reviewer` again.
- After round 3 without approval → stop, summarize the remaining MUST items.

## 5. Publish
Skip if `--no-publish`, or mode is `refactor` without `--release`, or the plan's bump is `none`.
Otherwise Agent `publisher` with the work folder.

## 6. Report to the owner (short)
- What changed (3–6 bullets), version before → after.
- Gate result, review rounds used, anything unverified (JS checked by hand or not, translations).
- publish.md summary (or why publishing was skipped).
- The suggested commit message in a fenced block. **Never commit, stage or offer to.**

## Rules for you
- Pass agents paths, not pasted file contents.
- Never fix code yourself between steps — send it back to the right agent.
- Keep your own messages between steps to one line each.
