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
   **The cover must be portrait** (a vertical poster, about 2:3), since the show list displays covers in a 2:3 box. If the IMDb primary image is landscape or fails 2a (e.g. it is a later season's poster), look for the season's official vertical poster elsewhere (TheTVDB posters page, see step 5; Brave Images: `"<show name> <season/year> poster"`, Netflix / TMDB / mydramalist poster pages) and verify its width and height.
2. **Episode guide** for the season (`/title/tt.../episodes/?season=N`): number, title, air date and the summary of every episode.
3. **Cast** (`/title/tt.../fullcredits/`): only the season's contestants (skip host, judges, crew). Photos come from step 2a, not from IMDb.
4. **Eliminations**: IMDb rarely states them. Read the episode summaries, then open the season's Wikipedia page (English or the show's language) and use its elimination table / "Contestant progress" section. If IMDb and Wikipedia disagree, follow Wikipedia and note it in the report.

5. **Photos — bulk cast sources first, Brave Images as fallback.** One cast page gives many photos at once; per-contestant Brave searches are slow and Brave shows a bot check ("Verifying you're not a bot") after ~25 searches, which only the user can clear. Try in this order:
   1. **TheTVDB** (best, especially for Netflix shows): search `https://thetvdb.com/search?query=<show>` to get the numeric series URL (`/series/<id>-<slug>`; the plain slug URL can 404), then open `/series/<id>-<slug>/people`. Contestant images are `https://artworks.thetvdb.com/banners/v4/actor/<id>/photo/<file>.jpg`, often the official promo portraits (300×450, portrait, pre-season, consistent style). The page may list several seasons / international versions: match by name. Romanizations differ (Sung/Seong, Kyu/Gyu, Hun/Hoon, Young/Yeong, Min-u/Min-woo, stage names vs real names like "Kkang Mi" = "Kang Eun Mi"), so normalize names and match the leftovers by hand, then check the face. The same site has posters at `/series/<id>-<slug>/artwork/posters` (680×1000) — a good source for `show.cover_url` when the IMDb image is not suitable (e.g. foreign-language poster).
   2. **MyDramaList** (Asian shows): `https://mydramalist.com/<id>-<slug>/cast` lists contestants with roles like "[Contestant #12]" — useful to match by contestant number. Thumbnails are `https://i.mydramalist.com/<code>_5s.jpg`; replace `_5s` with `_5c` for the 300×~360 portrait headshot. Hotlinking works with no referrer.
   3. **Fandom wiki** of the show (`<show>.fandom.com/api.php?action=query&generator=categorymembers&gcmtitle=Category:<...>&prop=pageimages&piprop=original`): often incomplete, but cheap to check.
   4. **Brave Images** for whoever is still missing: open `https://search.brave.com/images?q=<URL-encoded "<show name> <participant name>">` (show name without the season suffix). Navigate the tab to each query (a `fetch()` from the page gets the bot page) and read the results from the page HTML (`results:[{title,url,...,properties:{url,...,height,width}}]`). Take the **original** image URL — not the `imgs.search.brave.com` proxy and not the result page URL. Open the source page to confirm it really shows that person (common names!). For minor contestants Brave mostly returns generic show posters; prefer `null` over a wrong image.
      - **Use Claude in Chrome (the user's real Chrome) for these searches, not the built-in browser**: the built-in pane gets HTTP 429 / a bot check after ~25 searches, while Chrome kept going (2 Chrome browsers may be connected: ask which one with AskUserQuestion, then `select_browser`). Query = `<athlete name> <sport in the show's language>` (e.g. Italian: "Sara Lisanti trapezista"; Spanish: "Jahir Ocampo clavadista"), not the show name.
      - Install an extractor once in `localStorage` on search.brave.com (a function that parses `results:[{title,url,...source:"...",...height,width,...properties:{url:"<original>"}}]` from `document.documentElement.innerHTML`, keeps only results whose title/page URL contains the athlete's name tokens, drops gettyimages/shutterstock/alamy/pinterest/reddit/facebook and winner/finale words, requires https and ≤500 chars), then run it with `eval(localStorage.ex)('<name>')` after each `navigate`. Send them with `browser_batch`, about 6 searches per call: bigger batches time out or lose the result (a lost read-only batch can simply be repeated). Occasionally a call fails with "Cannot access a chrome-extension:// URL" or "[BLOCKED: Cookie/query string data]": just retry it.
      - **Always verify the picks visually before saving them**: put all candidates in an `<img referrerpolicy="no-referrer">` grid on a neutral page (example.org in the built-in browser; JS on it is flaky in Chrome), check `naturalWidth` (0 = hotlink blocked) and take one screenshot. Reject: face not visible (helmet, back turned, far away, silhouette), more than one person or collages, and results that belong to someone else with a similar name. Search results for obscure athletes are often wrong, so expect to keep only ~40-60%.

   To check many candidates at once, replace the body of a page on the image host's own site (e.g. the mydramalist / thetvdb tab; search.brave.com's CSP blocks external images and `file://` pages cannot be opened) with a grid of `<img referrerpolicy=no-referrer>` labeled by contestant number, read `naturalWidth`/`naturalHeight`, and take one screenshot. Write the chosen URL to `participants[].photo_url`.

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
- Translations: also fill `name_en`, `name_es`, `description_en`, `description_es` on `show` (and on `show.series` when present) and `short_description_en`, `short_description_es`, `long_description_en`, `long_description_es` on every participant. They are faithful translations of the PT text with nothing added. Use Netflix's official localized title when one exists; otherwise keep the original title and translate only generic words ("Temporada 2" -> "Season 2" / "Temporada 2"). Keep ages, cities and player numbers. Never write winner, won the, champion, finalist, finale, eliminated, ganador, campeón, campeona, finalista or eliminad- unless the PT text says exactly that. Participant names are never translated.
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
Report the summary line it prints. Images are stored as URLs; nothing is downloaded. The import is idempotent, so re-running after a fix is safe. By default a re-import keeps participant photos already stored (the summary says `Fotos mantidas: N`); only a file with `"overwrite_photos": true` replaces them.

## Refresh images only (`--images-only`, "buscar as imagens de novo")
For `imports/<slug>.json` (or every `imports/*.json` when the user asks for all):
1. Read the JSON. If there is no `imports/<slug>.json` but the show is in the database, export it first (show, series/season, participants, episodes with `eliminated` from `Participant.eliminated_in`) into that format. Re-find the cover (step 2.1) and **every** participant photo (step 2.5) following 2a, **ignoring the current values**.
2. Change only `show.cover_url` and `participants[].photo_url`; leave everything else untouched. When no new safe image is found, keep the current value (and say so).
3. Add top-level `"overwrite_photos": true` to the refreshed JSON (next to `show`). Without it, re-import keeps every participant `photo_url` already stored (including photos published by community voting) and only fills participants that have none; with it, a non-empty URL replaces the stored one. `null` always keeps it; covers are always replaced by a non-empty URL. Validate with `--check` (step 4); import only if asked (step 5).

## 6. Report to the user
- Path of the JSON and whether it was imported.
- Counts: participants, episodes, eliminations found.
- Sources used (URLs).
- Images: for each, the chosen URL and its source page; participants left without a photo.
- Gaps: fields left `null`, IMDb/Wikipedia disagreements.
