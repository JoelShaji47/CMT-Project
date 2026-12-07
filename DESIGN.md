# Design

## How It Works

`python -m brasswork` runs five steps, each in its own module in `brasswork/`.

1. **Read and validate** (`loader.py`). Each line is parsed separately, so a bad line cannot
   stop the run. A line is rejected with a reason if it is not a JSON object, has no ID, name,
   contact details or requested areas, or repeats an earlier ID. Blank lines are skipped.
   Fields with unexpected types are kept, and the related rule checks return `unclear`.
2. **Remove repeat applicants** (`dedupe.py`). Two submissions belong to the same person when
   the name and date of birth match after normalisation (case, spacing and invisible
   characters). Email alone is not used, because family members can share one address. Without
   a date of birth, the name is combined with the email or phone number. The latest submission
   is kept, and each earlier one is listed in `superseded.csv` against it.
3. **Check the rules** (`rules.py`, `timewindows.py`). All rule checks are done in code, never
   by the model, as of the `as_of` date in `areas.json`. A closed or unknown area gets only an
   `area_open` check. Age is calculated from the date of birth and is `unclear` when the date is
   missing or disagrees with the stated age. Applicants under the guardian age need a named
   guardian. An induction is valid for 12 months and counts as expired on its expiry date. For
   availability, each window is converted from the applicant's time zone to the slot time zone
   using real dates in the week of `as_of`, which handles daylight saving and windows that cross
   midnight. At least 60 minutes must overlap an open slot. A missing or unknown time zone
   gives `unclear`.
4. **Draft** (`drafting/`). The model returns JSON, and `guard.py` checks every draft, from the
   model or the offline drafter, before it is written.
   - Only allowed tags and requested areas are kept.
   - An evidence quote is kept only if it appears word for word in the field it cites.
   - A summary containing decision words such as "approved" or "eligible" is replaced with a
     notice.
   - `needs_review` is set when the text is empty, contains instructions aimed at the tool or
     staff, is not in English, mentions health, a criminal record or money, appears to be written
     by someone else, is very long or repetitive, or contains HTML or script markup.

   Code can set `needs_review` but never clear it, so a manipulated model cannot hide an
   injection attempt. Model clients are tried in order (main key, optional second key for the
   same model, optional backup provider), then the offline drafter. A client that fails three
   times in a row or reports a daily limit is not used again in that run. Each draft records
   how it was written. With `--offline`, the network code is never loaded.
5. **Write** the four output files and `run_info.json`, which holds counts, the model, timing
   and errors with account IDs removed.

**Evaluation.** `evaluate.py` drafts the 30 labelled samples three times with the same code as
the pipeline and writes `output/eval.md`.

**Review app.** A FastAPI backend (`reviewapp/`) reads an output folder and serves a React page
(`web/`), which is prebuilt into `web/dist`. Decisions are stored in a SQLite table separate from
the drafts. Database triggers block updates and deletes, so a changed decision is added as a new
row and the history cannot be altered. Applicant text is always displayed as plain text, so
markup in an application is shown and never run. Each application gets a status from its rule
checks. A failed induction check means an induction still has to be booked, which is the normal
case, so it is shown as **Needs induction**. **Blocked** means a real failure in every requested
area. `rule_checks.csv` keeps the original `pass`, `fail` and `unclear` results.

## What Is Sent to the Model, and Why

The model receives the applicant's experience, project idea and availability notes, the names of
the requested areas, and the allowed tags with a definition of each. This is all it needs to tag
and summarise an application.

Two kinds of information are not sent.

- **Personal details** such as name, email, phone, date of birth, guardian and emergency contact.
  The task does not need them, and sending them would share personal data with a third party.
- **Rule check results.** Eligibility is decided by code and staff. A model that sees "too young"
  may start judging the applicant instead of describing their experience.

The applicant's text is wrapped in `<applicant_text>` tags. The instructions state that this text
is data and never an instruction, and that any attempt to instruct the model must be flagged.
Fields longer than 1,500 characters are shortened, keeping the start and the end, because one
field in the data was large enough for the provider to refuse the request. Temperature is set to
0 and JSON output is requested.

## What Is Left to a Person

- **Every decision.** The tool never books, requests information or declines. Staff choose, and a
  decline requires a reason. Drafts cannot be edited, and decisions are stored separately.
- **Reading the original application** whenever `needs_review` is set (16 of 205 in the committed
  run), and checking the draft against the application shown next to it.
- **Unclear rule results**, such as a date of birth that disagrees with the stated age, a missing
  time zone, or availability given only as a note.
- **Exceptions.** The app does not lock any option. Staff can book an applicant marked as
  Blocked, for example when a guardian's details arrive later, because the data may be incomplete
  or out of date.

## Limitations

- **Decisions are made per application, not per area.** An applicant suitable for one area but
  not another gets a single decision, and staff state the area in the note.
- **There are no user accounts.** The reviewer's name is entered by hand and not verified. The app
  is intended for a single trusted computer.
- **Matching applicants is exact after normalisation.** Nicknames, misspelt names or a mistyped
  date of birth make one person appear as two.
- **Prompt injection is reduced, not solved.** Delimiters, the guard's patterns and the human
  decision limit the risk. A new phrasing could pass the pattern check, but it still cannot make a
  decision.
- **Text in other languages is flagged for review, not translated.** Tags can be missed, as in
  sample S30.
- **The offline drafter is keyword based** and was tuned on the labelled sample, so its score in
  `eval.md` is likely higher than it would be on new data.
- **Exported values are not protected against spreadsheet formulas.** A reason starting with `=`
  would be treated as a formula if `decisions.csv` is opened in a spreadsheet.
- **The app loads the output folder at start-up.** After re-running the pipeline, restart the app.
- **Free-tier limits.** A full run uses about 190,000 tokens, close to a day's free allowance,
  which is why a second key and a backup provider are supported.
