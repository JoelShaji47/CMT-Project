# Changelog

All notable changes to this project. Versions match git tags.

## [v0.1] - 2026-12-04

The pipeline works end to end in offline mode.

### Added
- `python -m brasswork --input <folder> --output <folder> [--offline]`.
- Line-by-line loading and validation; unusable lines go to `rejected.csv` with a reason
  (invalid JSON, not an object, missing id/name/contact/areas, repeated `application_id`).
  The id is recovered from broken JSON where possible.
- De-duplication of repeat applicants (same cleaned name + date of birth); every earlier
  submission points directly at the latest one in `superseded.csv`. Siblings sharing an email stay separate.
- Rule checks in code for every requested area (`area_open`, `age`, `induction`, `availability`),
  with real time-zone conversion, midnight-crossing windows and the 12-month induction rule.
- Offline drafter (keyword tags with negation handling) and a guard applied to every draft:
  allowed tags only, quotes must be exact, no decision wording, and `needs_review` raised for
  empty text, injected instructions, non-English text, sensitive disclosures, long/repetitive
  text and HTML/script markup.
- Tests for each data quirk, an end-to-end run, and a run on deliberately mangled input.
