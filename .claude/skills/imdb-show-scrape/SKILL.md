---
name: imdb-show-scrape
description: Scrape a reality show season from IMDb (cross-checked with Wikipedia for eliminations) into the whoWasThat import JSON (show cover from IMDb, contestant photos from Brave Images), validate it and optionally import it; can also refresh only the images of an existing import. Use when the user asks to scrape, fetch, pull or import a reality show / season from IMDb, or to "create the JSON" for a show, or to re-fetch / refresh the images of an imported show.
argument-hint: "<show name> [season N] [--import] [--images-only]"
---

# Scrape a reality show from IMDb into whoWasThat

`$PY` below is `.venv/Scripts/python` on Windows and `.venv/bin/python` elsewhere.

Produces `imports/<slug>.json` in the format of `docs/import_format.md`, validates it with the project's importer and, if the user asked (`--import` or "importa"), imports it.

## 1. Pin down what to scrape
- From the arguments: show name, season (ask if the show has several seasons and none was given), and whether to import at the end.
- If the IMDb search returns several shows with that name (remakes, other countries), list them (title, year, country) and ask which one.

## 2. Browse
Use the browser the session prefers (Claude in Chrome if available, otherwise the built-in browser). Read pages as text (`get_page_text` / `read_page`) rather than screenshots. Do not sign in, accept only essential cookies, do not click ads.

Collect, in this order:
1. **IMDb title page** (`https://www.imdb.com/title/tt.../`): name, year, synopsis, and the title's primary image (poster / key art) as the direct `https://m.media-amazon.com/images/M/...jpg` URL → `show.cover_url` (subject to the image rules in 2a).
   **The cover must be portrait** (a vertical poster, about 2:3), since the show list displays covers in a 2:3 box. If the IMDb primary image is landscape or fails 2a (e.g. it is a later season's poster), look for the season's official vertical poster elsewhere (Brave Images: `"<show name> <season/year> poster"`, Netflix / TMDB / mydramalist poster pages) and verify its width and height.
2. **Episode guide** for the season (`/title/tt.../episodes/?season=N`): number, title, air date and the summary of every episode.
3. **Cast** (`/title/tt.../fullcredits/`): only the season's contestants (skip host, judges, crew). Photos come from step 2a, not from IMDb.
4. **Eliminations**: IMDb rarely states them. Read the episode summaries, then open the season's Wikipedia page (English or the show's language) and use its elimination table / "Contestant progress" section. If IMDb and Wikipedia disagree, follow Wikipedia and note it in the report.

5. **Photos — Brave Images, for every contestant**: open
   `https://search.brave.com/images?q=<URL-encoded "<show name> <participant name>">` (show name without the season suffix; add the season only if the results mix seasons). Take the **original** image URL — not the `imgs.search.brave.com` proxy thumbnail and not the result page URL. Open the source page to confirm it really shows that person (common names!) and prefer cast / promo portraits. Write it to `participants[].photo_url`.

### 2a. Image rules (cover and photos)
- Must be `https://`, at most 500 characters, and open directly as an image in the browser — including when hotlinked from another site with no referrer (some hosts, e.g. asianwiki.com, block that; check with `new Image()` + `referrerPolicy="no-referrer"` from the local app page).
- **Participant photos: prefer portrait** (taller than wide, ideally around 3:4) showing one person, since the app's cards are portrait. Brave's result data gives the image `width`/`height` (`properties` / `thumbnail`), so check them; use a landscape or square image only when no suitable portrait exists, and avoid collages and group shots.
- **Face first**: prefer headshots or head-and-shoulders shots where the face fills a good part of the frame (profile pictures on mydramalist / TMDB / IMDb name pages, cast promo portraits). Reject full-body, outfit (OOTD), travel or event shots where the person is small in the scene, even if portrait-shaped. Look at each candidate image itself (e.g. open the original URL and take a screenshot) before choosing; a result title alone is not enough. A recognizable face beats a larger or more portrait-shaped image.
- **No spoilers**: reject images from finale / reunion / winner coverage; reject when the URL, filename, alt text or caption contains words like winner, champion, finale, final, eliminated, eliminado, vencedor, campeão, trophy, troféu, or shows the cast of a later season. Prefer pre-season promotional material.
- No safe image found → `null`, and say so in the report.
- Record the source page of every image you choose, for the report.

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
$PY manage.py import_show imports/<slug>.json --check
```
Fix every reported error (usually name mismatches or someone eliminated twice) and run again until it passes.

## 5. Import (only if asked)
**Warning:** `import_show` writes to the database configured in `.env` (which may be production). Only import when the user explicitly asked.
```bash
$PY manage.py import_show imports/<slug>.json
```
Report the summary line it prints. Images are stored as URLs; nothing is downloaded. The import is idempotent, so re-running after a fix is safe.

## Refresh images only (`--images-only`, "buscar as imagens de novo")
For `imports/<slug>.json` (or every `imports/*.json` when the user asks for all):
1. Read the JSON. Re-find the cover (step 2.1) and **every** participant photo (step 2.5) following 2a, **ignoring the current values**.
2. Change only `show.cover_url` and `participants[].photo_url`; leave everything else untouched. When no new safe image is found, keep the current value (and say so).
3. Validate with `--check` (step 4); import only if asked (step 5). On re-import a non-empty URL replaces the stored one; `null` keeps it.

## 6. Report to the user
- Path of the JSON and whether it was imported.
- Counts: participants, episodes, eliminations found.
- Sources used (URLs).
- Images: for each, the chosen URL and its source page; participants left without a photo.
- Gaps: fields left `null`, IMDb/Wikipedia disagreements.
