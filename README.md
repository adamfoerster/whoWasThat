# Who Was That?

Django app for keeping track of reality show contestants episode by episode, spoiler-free.

## Features
- **Admin** (`/admin`): manage reality shows, episodes and contestants (photo, name, short and long description, episode they were eliminated in). Show covers and contestant photos are **external image URLs** (`cover_url`, `photo_url`), hot-linked by the browser with `referrerpolicy="no-referrer"`; uploaded files remain as a fallback when no URL is set, and a broken image falls back to the initials.
- **Public**: list of shows → contestants for the episode + list of episodes. Moving past the episode already watched asks for confirmation (spoilers); going back doesn't ask. A search field filters the shows list and the episode's participants in the browser (name/description; no server request).
- **Progress** = the episode the user is on (going back lowers it). Saved in `localStorage` (`wwt_progress`); when logged in, also on the account (`UserShowProgress`). On login, what was watched in the browser is copied to the account (shows the account already follows keep the account's progress).
- **Seasons**: shows can be grouped into a series (admin → Series, or `show.series` + `show.season` in the import JSON). The home page shows one card per series; with 2+ seasons it opens a season picker at `/series/<slug>/`. Each season keeps its own episodes, participants and spoiler progress.
- **JSON import**: admin → Reality shows → *Import JSON*, or `python manage.py import_show file.json`. Format in [docs/import_format.md](docs/import_format.md); prompt for generating the JSON from IMDb in [docs/imdb_scrape_prompt.md](docs/imdb_scrape_prompt.md). The importer stores image URLs and never downloads anything. `python manage.py fill_translations imports [--check]` fills missing EN/ES texts on shows, series and contestants that already exist, without touching episodes or eliminations, and reports what is still missing.
- **Languages**: PT / EN / ES via Django i18n (`locale/`). Show, series and contestant texts are stored in PT, EN and ES; English falls back to PT, Spanish to EN and then PT. After changing texts: `python manage.py makemessages -l pt_BR -l es --ignore=.venv` and `python manage.py compilemessages --ignore=.venv` (requires gettext).

- **Accounts**: sign-up with email + public username, email-only login at `/accounts/login/` (admin still uses the username), a confirmation link (required for photo suggestions) and password reset by email. The private profile page (`/accounts/profile/`, linked from the username in the header) shows the email state, the score and the user's own photo suggestions. Without `EMAILRELAY_URL`/`EMAILRELAY_KEY`, emails are only printed to the console/log.
- **Community photos**: users with a confirmed email can suggest a photo URL for a contestant (click the photo in the contestant window or page) and vote on other users' suggestions at `/photos/review/`. After 3 days, a suggestion with at least 4 votes and at least 75 % "yes" replaces the contestant's `photo_url`; below 75 % it is rejected (fewer than 4 votes: it stays open). Points: submitter +5 / -5, each voter +1 if they agreed with the result, -1 if not. Suggestions are resolved lazily during normal page views (no cron job needed on Render); `python manage.py resolve_photo_suggestions` resolves them on demand. The server never fetches a suggested URL: the suggest page previews the link in your own browser, and while your suggestion is pending you alone see it faded (marked "Your suggestion") in place of the photo on episode and participant pages. Admins can delete suggestions in the admin; deleting one also removes its votes and points.
- **Re-import and photos**: re-importing a show keeps contestant photos already stored (for example community-voted ones) and only fills contestants without a photo, unless the JSON has `"overwrite_photos": true` (see [docs/import_format.md](docs/import_format.md)).

## Setup
```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # fill in the MySQL details (and EMAILRELAY_* to send real email)
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Tests create a `test_<DB_NAME>` database, so the MySQL user needs `CREATE`/`DROP` permission:
```bash
python manage.py test
```

## Architecture
- `shows/models.py` — `RealityShow`, `Episode`, `Participant` (`eliminated_in` → `Episode`), `UserShowProgress`, and the community photo models `PhotoSuggestion` (with `objects.resolve_due()`), `PhotoVote` and `ScoreEvent` (score ledger; `ScoreEvent.total_for(user)`). `RealityShow.cover_src` / `Participant.photo_src` pick URL, else uploaded file, else nothing. `RealityShow.participants_at(ep)` lists everyone, with `is_out` for those already gone (someone eliminated in ep N shows as eliminated from N+1 onward, as in the design).
- `shows/views.py` — public pages, the progress API, and the photo suggestion, review and vote pages.
- `shows/static/shows/js/progress.js` — spoiler modal, contestant modal, localStorage and sync (`POST /api/progress/` and `/api/progress/sync/`), and the client-side list search. The episode view doesn't save progress; the JS only saves after the user confirms, so a single path serves both anonymous and logged-in users. When an episode ahead of the progress is opened via URL, a script in `<head>` hides the content until confirmation. It also shows the page-loading indicator (top bar and spinner after 150 ms) when a link or form leaves for another page of the site; opt out with `data-no-loading`.
- `shows/static/shows/css/app.css` — design theme (color tokens in `:root`).
- Database via PyMySQL (`pymysql.install_as_MySQLdb()` in `config/__init__.py`), no need for the MySQL C libraries.
- `accounts/` — `Profile` (email verification state), email-only `EmailBackend` and login form, sign-up, verification link and resend, password reset pages (`registration/`). `config/email.py` turns env values into Django settings: the emailrelay backend (`config/emailrelay.py`, stdlib HTTPS client) if both relay values are set, else console.

## Deploy (Render)
`render.yaml` declares `EMAILRELAY_URL`, `EMAILRELAY_KEY`, `DEFAULT_FROM_EMAIL` and `EMAIL_TIMEOUT`. Mail goes over HTTPS to the owner's emailrelay API (Render's free plan blocks SMTP). Set the secrets in the dashboard:

| Name | Purpose |
|---|---|
| `EMAILRELAY_URL` | Full https URL of the relay, **with trailing slash** (redirects are not followed). |
| `EMAILRELAY_KEY` | Relay API key. **Secret**: dashboard only, never in git. |
| `DEFAULT_FROM_EMAIL` | From header, default `whoWasThat <noreply@reinoeterno.online>`. The address must equal the relay source's `from_email`. |
| `EMAIL_TIMEOUT` | Optional, seconds, default `10` (`render.yaml` sets `15`). |

Set both relay variables or neither: with only one, or a non-https URL, startup fails. With neither, mail is only logged. If mail does not arrive, check the logs for the `Could not send verification email` warning, which is followed by `emailrelay HTTP <status>: <error> (<detail>)` (401 bad key, 403 sender not allowed, 429 rate limit, 502 SMTP refused). A successful send logs `emailrelay accepted <message_id>`.

**Legacy accounts**: users created before 0.5.0 have no email and cannot sign in on the site. After deploying, sign in at `/admin/` with username + password, open Users, and fill in the missing emails (also resolve any shared email). Then they sign in by email, or use "Forgot your password?".
