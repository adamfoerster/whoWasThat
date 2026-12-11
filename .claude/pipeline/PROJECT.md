# whoWasThat — project adapter for the pipeline

| Key | Value |
|---|---|
| Stack | Django 5.2, PyMySQL, django-environ, Pillow; vanilla JS + CSS |
| Apps | `shows`, `accounts`; settings in `config/` |
| Python | `.venv` — `.venv/Scripts/python` on Windows, `.venv/bin/python` elsewhere (`$PY` below). Missing → `python -m venv .venv` + `pip install -r requirements.txt`, then say so |
| Env | `.env` (copy of `.env.example`). Tests need MySQL with `CREATE`/`DROP` (they create `test_<DB_NAME>`) |
| Tests (fast) | `$PY manage.py test shows` (or `accounts`) |
| **Gate** | `$PY manage.py check && $PY manage.py makemigrations --check --dry-run && $PY manage.py test` |
| i18n | `$PY manage.py makemessages -l pt_BR -l es --ignore=.venv` then `compilemessages --ignore=.venv` (needs gettext) |
| Version lives in | `VERSION` (not yet — **G1**) |
| CHANGELOG | `CHANGELOG.md`, Keep-a-Changelog (not yet — **G1**) |
| Test fixtures | `BaseShowTestCase` in `shows/tests.py` (show "Ilha", ep1–3, Ana/Bia/Caio, user `joao`, `TEMP_MEDIA`, `TINY_GIF`) |
| Run locally | `$PY manage.py runserver` → http://127.0.0.1:8000 (admin at `/admin`) |
| Import | `$PY manage.py import_show <file.json> [--check]`; format `docs/import_format.md` |
| Deploy check | `$PY manage.py check --deploy` with production-like env; `collectstatic --noinput --dry-run` |
| Deploy target | none recorded — the publisher prepares, never deploys |

## Convergence backlog
- [ ] **G1** No version or changelog → add `VERSION` (start `0.1.0`), `CHANGELOG.md`, show the version in the footer, and a test that `VERSION` matches the newest CHANGELOG heading.
- [ ] **G2** No single gate command → add `scripts/verify` (or a `verify` management command) running check + migrations check + tests + version/changelog agreement.
- [ ] **G3** No `CLAUDE.md` → write one from this file and STANDARD.md, keeping the app-specific rules.
- [ ] **G4** All tests in one `shows/tests.py`; `accounts` has none → split into a package and cover login/progress-merge.
- [ ] **G5** `progress.js` has no automated check → extract the pure logic (merge, compare) and decide on a small harness, or document the manual browser check.
