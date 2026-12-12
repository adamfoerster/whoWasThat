# Changelog

All notable changes to this project are documented here. Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versioning: [SemVer](https://semver.org/).

## [Unreleased]

## [0.8.0] - 2026-12-12

### Added
- When you open another page (a link or a form), a loading bar and spinner appear if it takes more than a moment, and disappear when the page shows. They also clear when you go back or forward. Middle/ctrl-clicks, new tabs, links to other sites and windows that open on the same page are not affected. Respects reduced motion. PT-BR and ES translations. No migration, no new dependency.

## [0.7.0] - 2026-12-11

### Added
- The photo suggestion page previews the pasted link next to the current photo before you send it (loaded by your browser only; the server never fetches it) and warns when the link does not load an image. The warning does not block sending.
- While your suggestion is waiting for votes, you see it faded, marked "Your suggestion", in place of the participant's photo on episode and participant pages. Nobody else sees it. Once it is published everyone sees it normally; if it is rejected it disappears. If the suggested link is broken, the current photo shows instead.
- PT-BR and ES translations for the new strings. No migration, no new dependency.

## [0.6.0] - 2026-12-10

### Added
- Confirmed users can suggest a photo URL for a participant (from the participant window or page) and vote on other users' suggestions at `/photos/review/`. After 3 days, a suggestion with at least 4 votes and at least 75 % "yes" replaces the participant's photo. Points: submitter +5 or -5, voters +1 or -1. Each user can have one pending suggestion per participant, and a URL can be pending only once; both rules are checked again under a row lock when the suggestion is saved, so a double-click does not create duplicates. The new private profile page (`/accounts/profile/`) shows the score. Suggestions are resolved during page views; `manage.py resolve_photo_suggestions` resolves them on demand. Migration `shows/0007_photo_suggestions`. No new dependency.
- The optional import key `"overwrite_photos": true`.
- Site pages now show Django messages (for example the confirmation after suggesting a photo); the username in the header links to the profile, and confirmed users get a "Review photos" link.
- PT-BR and ES translations for the new strings.

### Changed
- Re-importing a show no longer replaces a participant's stored `photo_url` unless the JSON has `"overwrite_photos": true`. New participants and participants without a photo still get the URL. The import summary reports how many photos were kept. Covers are unchanged.

### Upgrade note
- Scripts or files that relied on re-import to refresh photos must add `"overwrite_photos": true`.
- Run `python manage.py migrate` (`shows/0007_photo_suggestions`).

## [0.5.1] - 2026-12-10

### Fixed
- Verification and password-reset emails are now sent through the owner's emailrelay HTTPS API, because Render's free plan blocks SMTP. Set `EMAILRELAY_URL` and `EMAILRELAY_KEY`. If neither is set, mail is only logged and `check --deploy` warns (`accounts.W001`). Setting only one of them, using a non-https URL or a URL with no host, or a key containing whitespace or non-ASCII characters (for example a trailing newline pasted into Render), stops startup. A relay failure or timeout (`EMAIL_TIMEOUT`) never fails sign-up or password reset.

### Removed
- SMTP settings `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD` (SMTP never worked on Render). No new dependency.

## [0.5.0] - 2026-12-09

### Added
- Email sign-up with a public username (no `@`, unique ignoring case); email-only site login; a confirmation link sent after sign-up, with "Send again" (60 s throttle); password reset by email with pages in the site layout. Nothing is gated on verification yet.
- SMTP configured through `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `DEFAULT_FROM_EMAIL`, `EMAIL_TIMEOUT`; with no `EMAIL_HOST`, mail is only logged. `check --deploy` warns (`accounts.W001`) when it is unset.
- `accounts.Profile` (migration `0001_initial`) and an `accounts` test package.
- PT-BR and ES translations for the new strings.

### Changed
- Site login uses email instead of username. Admin login (`/admin/login/`) is unchanged.
- STANDARD 1.6 now allows time-limited outbound email.

### Fixed
- Wrong-password message on the site login says email, not username; the 60 s resend throttle also covers failed sends and now shows a message; password reset is refused for an email shared by more than one account.

### Upgrade note
- Accounts created before 0.5.0 with no email cannot sign in on the site until an admin adds their email in Admin > Users; the same applies to accounts that share an email. Admin sign-in still uses the username.

## [0.4.1] - 2026-12-08

### Fixed
- Header on phones fits on one row: on narrow screens the language selector shows only the language code (PT / EN / ES; full name kept for screen readers) and the "Progress saved in this browser" note is hidden. Desktop is unchanged.

## [0.4.0] - 2026-12-08

### Added
- Show, series and contestant texts in English and Spanish (`name_*`/`description_*` on shows and series, `short_description_*`/`long_description_*` on contestants); pages follow the active language, with Spanish falling back to English and then Portuguese, and English to Portuguese. Import JSON accepts the new keys. New `fill_translations` command fills missing translations from import files without touching episodes, eliminations or contestants' names. All bundled imports carry EN/ES texts.
- Admin: the new fields on Series, Reality show and Participant forms; series and show search also matches the EN/ES names.

## [0.3.0] - 2026-12-08

### Added
- Search field on the home page (shows and series) and on the episode page (participants): filters the list in the browser as you type, ignoring case and accents. Matches names and short descriptions only, so it reveals nothing beyond what the episode already shows.
- PT-BR and ES translations for the new strings.

## [0.2.0] - 2026-12-08

### Added
- Seasons: a `Series` groups reality shows as numbered seasons (`season_number`, unique per series). Home shows one card per series with the season count; a season picker at `/series/<slug>/` (one season redirects straight to it). Episode pages link back to the picker. Progress and spoiler protection stay per season.
- Admin: Series with a read-only season list; Reality shows list and filter by series.
- Import JSON accepts optional `show.series` and `show.season`.
- PT-BR and ES translations for the new strings.

### Changed
- The "Following" cards on the home page are built from a show index, so they also work for anonymous progress.

## [0.1.0] - 2026-12-08

### Added
- Show cover images and participant photos as external image URLs (`cover_url`, `photo_url`); the importer stores URLs instead of downloading files; the IMDb scrape skill finds covers on IMDb, participant photos on Brave Images, and can refresh only the images of an existing import.
- Broken external images fall back to the participant's initials (or disappear, for covers).
- `VERSION` file and this changelog.

### Changed
- Import JSON accepts `show.cover_url`; image URLs must be `https://` and at most 500 characters (`http://` is now rejected).
- Admin forms enforce the same `https://`-only rule for `cover_url` and `photo_url`. Covers and photos crop from the top (posters keep their heads and titles).
- `import_show --no-photos` and the admin checkbox now ignore image URLs instead of skipping downloads; the summary reports `N imagens`.

### Removed
- Photo downloading during import (no network requests at import time).
