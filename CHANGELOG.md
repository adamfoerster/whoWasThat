# Changelog

All notable changes to this project are documented here. Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versioning: [SemVer](https://semver.org/).

## [Unreleased]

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
