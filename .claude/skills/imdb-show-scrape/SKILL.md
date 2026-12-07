---
name: imdb-show-scrape
description: Scrape a reality show season from IMDb (cross-checked with Wikipedia for eliminations) into the whoWasThat import JSON, validate it and optionally import it. Use when the user asks to scrape, fetch, pull or import a reality show / season from IMDb, or to "create the JSON" for a show.
argument-hint: "<show name> [season N] [--import]"
---

# Scrape a reality show from IMDb into whoWasThat

Produces `imports/<slug>.json` in the format of `docs/import_format.md`, validates it with the project's importer and, if the user asked (`--import` or "importa"), imports it.

## 1. Pin down what to scrape
- From the arguments: show name, season (ask if the show has several seasons and none was given), and whether to import at the end.
- If the IMDb search returns several shows with that name (remakes, other countries), list them (title, year, country) and ask which one.

## 2. Browse
Use the browser the session prefers (Claude in Chrome if available, otherwise the built-in browser). Read pages as text (`get_page_text` / `read_page`) rather than screenshots. Do not sign in, accept only essential cookies, do not click ads.

Collect, in this order:
1. **IMDb title page** (`https://www.imdb.com/title/tt.../`): name, year, synopsis.
2. **Episode guide** for the season (`/title/tt.../episodes/?season=N`): number, title, air date and the summary of every episode.
3. **Cast** (`/title/tt.../fullcredits/`): only the season's contestants (skip host, judges, crew). For each, the primary photo URL: open the person page if needed and take the direct image URL (`https://m.media-amazon.com/images/M/...jpg`). Remove IMDb's resize suffix (the `._V1_...` part before `.jpg`) only if the bare URL still loads; otherwise keep it as is.
4. **Eliminations**: IMDb rarely states them. Read the episode summaries, then open the season's Wikipedia page (English or the show's language) and use its elimination table / "Contestant progress" section. If IMDb and Wikipedia disagree, follow Wikipedia and note it in the report.

If a page fails to load or blocks automated access, say so and continue with the other sources. Never invent data.

## 3. Build the JSON
Follow `docs/import_format.md` exactly (example: `docs/example_show.json`):
- `show.slug`: lowercase, no accents, hyphens, plus the season (e.g. `survivor-45`).
- `show.description` and each `long_description`: 1–3 sentences **written by you**, no copied biographies, and **no spoilers** about who wins or leaves, since the app exists to avoid spoilers.
- `short_description`: one line (job, age, city), max 200 chars.
- `eliminated`: who **leaves** in that episode (quits and expulsions count). Empty list if nobody; several names for double eliminations. Finalists and winner never appear. Names must match `participants[].name` exactly.
- Unknown values are `null`; an uncertain elimination stays out of `eliminated` and goes in the report.

Write it with the Write tool to `imports/<slug>.json`.

## 4. Validate
```bash
.venv/bin/python manage.py import_show imports/<slug>.json --check
```
Fix every reported error (usually name mismatches or someone eliminated twice) and run again until it passes.

## 5. Import (only if asked)
```bash
.venv/bin/python manage.py import_show imports/<slug>.json
```
Report the summary line it prints, including photo warnings. The import is idempotent, so re-running after a fix is safe.

## 6. Report to the user
- Path of the JSON and whether it was imported.
- Counts: participants, episodes, eliminations found.
- Sources used (URLs).
- Gaps: fields left `null`, photos not found, IMDb/Wikipedia disagreements.
