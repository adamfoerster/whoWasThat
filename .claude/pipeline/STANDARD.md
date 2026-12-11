# whoWasThat — engineering standard

The rules every pipeline agent applies. What is specific to commands, paths and known gaps lives in
`.claude/pipeline/PROJECT.md`. When this file and `CLAUDE.md` (if one exists) disagree,
`CLAUDE.md` wins — and the disagreement goes into the convergence backlog in `PROJECT.md`.

---

## 1. Product principles (non-negotiable)

1. **Spoiler-free above all.** Nothing on a page for episode N may reveal what happens after N:
   not an elimination, not a count, not a photo state, not a title, not an API response, not a
   cached fragment, not an `<img alt>`. Every feature that shows participants or episodes needs a
   test that a later elimination is **invisible** at an earlier episode.
2. **Elimination semantics are fixed:** someone `eliminated_in` episode N is shown as eliminated
   from episode N+1 onward (`RealityShow.participants_at`). Do not reinvent this in views or JS.
3. **Moving forward asks, moving back doesn't.** Progress only advances after the user confirms;
   the episode view never saves progress on its own.
4. **Anonymous and logged-in users share one path.** Progress lives in `localStorage`
   (`wwt_progress`) and, when logged in, also in `UserShowProgress`. On login, browser progress is
   merged into the account; shows the account already follows keep the account's value.
5. **Imports are validated before they write.** `import_show --check` and the admin import share
   one importer (`shows/importers.py`); bad input reports errors and writes nothing.
6. **No external calls at request time.** The app does not fetch IMDb or any other data while
   serving a page. Scraping is an offline step (`imdb-show-scrape` skill) that produces JSON. The
   one exception is outbound email (verification, password reset). It goes over HTTPS to the
   owner's emailrelay API (`config/emailrelay.py`), is bounded by `EMAIL_TIMEOUT`, and a failed
   send never fails the request.
7. **Never touch production data when verifying.** Tests use Django's `test_<DB_NAME>` database
   and a temporary `MEDIA_ROOT`; manual checks use a local/dev database, never production.

## 2. Architecture target

```
config/            settings (django-environ, .env), urls
shows/             models, views, importers, admin, management commands, templates, static
  static/shows/    css/app.css (tokens in :root), js/progress.js (spoiler modal, sync)
accounts/          sign-up/login views and templates
templates/         base.html, admin overrides
locale/            pt_BR, es (.po/.mo) — English is the source language
docs/              import format, scrape prompt
```

- Domain rules live on models/managers (e.g. `participants_at`), not in templates or JS.
- Views stay thin; JSON endpoints validate input and return explicit status codes.
- Every user-facing string goes through Django i18n (`{% translate %}`, `gettext`) with **real**
  PT and ES translations in `locale/`, and `.mo` files recompiled.
- Styling uses the tokens in `app.css` `:root`; no one-off hex colours.
- Schema changes come with a migration; `makemigrations --check` must be clean.
- No new dependency in `requirements.txt` without saying why in the plan.

## 3. Version & release

- Version lives in the `VERSION` file at the repo root once it exists (see backlog **G1**).
  `CHANGELOG.md` in Keep-a-Changelog form: `## [Unreleased]` while working,
  `## [X.Y.Z] - YYYY-MM-DD` on release.
- SemVer from the user's point of view: feature → MINOR, fix → PATCH, breaking change to the
  import JSON format or a destructive migration → MAJOR. Pure refactors do not bump.
- The gate (PROJECT.md) must be green before anything is called done.

## 4. Testing standard

- Django `TestCase` in `shows/tests.py` / `accounts/tests.py` (split into a `tests/` package when a
  file passes ~600 lines). Build fixtures with `setUpTestData`, as `BaseShowTestCase` does.
- **Tests are written before the implementation** and must be seen failing for the right reason
  (assertion, or a missing symbol the plan names — not an import typo).
- Every bug fix has a regression test that fails without the fix.
- Spoiler rule (§1.1) tested by asserting the *absence* of later data in the rendered HTML/JSON.
- Expected values hand-computed and written literally. No tests that cannot fail.
- JS (`progress.js`) has no harness: keep logic small, verify it in a real browser against
  `runserver` and say that is what was done.

## 5. Git

**Never commit, stage, push or offer to.** Leave the tree ready and end with a suggested
Conventional Commit message. The owner reviews and commits by hand.

## 6. Orchestration

| Command | Pipeline |
|---|---|
| `/feature` | planner → tester (red) → implementer (green + docs + bump MINOR) → reviewer ⟲ → publisher |
| `/fix` | planner (root cause) → tester (regression red) → implementer (bump PATCH) → reviewer ⟲ → publisher |
| `/refactor` | planner → tester (characterization, green on current code) → implementer (no bump) → reviewer ⟲ → publisher only with `--release` |

Hand-offs are files in `.claude/work/<slug>/` (`plan.md`, `tests.md`, `impl.md`, `review.md`,
`publish.md`), git-ignored. The reviewer loop runs at most **3** rounds.
