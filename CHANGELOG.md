# Changelog

All notable changes to this project are documented here. Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versioning: [SemVer](https://semver.org/).

## [Unreleased]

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
