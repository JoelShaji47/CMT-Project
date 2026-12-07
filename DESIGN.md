# Design

## How it works

`python -m brasswork` runs five steps, each a small module in `brasswork/`.

1. **Read and validate** (`loader.py`). Each line is parsed on its own, so one bad line cannot
   stop the run. A line is rejected, with the reason, if it is not a JSON object, lacks an id,
   name, contact (email and phone both empty) or requested areas, or repeats an earlier id.
   Blank lines are skipped. Odd field types are kept, and the rule checks report `unclear`.
2. **Repeat applicants** (`dedupe.py`). The same person is the same cleaned name and date of
   birth, after removing invisible characters and differences in case and spacing (so the two
   Zoya Menon submissions match). Email alone is not used: siblings share a family email. Without a date of birth, name plus email or phone is used. The latest `submitted_at`
   wins, and every earlier submission points straight at it in `superseded.csv`.
3. **Rule checks** (`rules.py`, `timewindows.py`). These are done by code, never by the model, and
   are judged as of the `as_of` date in `areas.json`. A closed or unknown area gets only its
   `area_open` row. Age comes from the date of birth. If it disagrees with the stated age, or the
   date is missing, the result is `unclear`. Under `guardian_below`, a named guardian is required.
   An induction is valid for 12 months; on the expiry date it has expired. For availability, each
   window is converted from the applicant's time zone to the slot time zone using real dates in
   the week of `as_of`, so daylight saving is right. A window like 21:00–00:00 crosses midnight.
   At least 60 minutes must overlap an open slot. A missing or unknown time zone gives `unclear`.
4. **Drafts** (`drafting/`). The model returns JSON. Then `guard.py` checks every draft, from the
   model or the offline drafter, before it is written:
   - only allowed tags and requested areas are kept;
   - an evidence quote is kept only if it appears word for word in the field it names;
   - a summary with decision words ("approved", "eligible", ...) is replaced by a notice;
   - `needs_review` is set by code when the text is empty, contains instructions aimed at the tool
     or staff, is not in English, mentions health, a criminal record or money, seems written by
     someone else, is very long or repetitive, or contains HTML or script markup.

   Code can raise `needs_review` but never lower it, so a fooled model cannot hide an injection.
   Model clients are tried in order: main key, optional second key for the same model, optional
   backup provider, then the offline drafter. A client that fails 3 times in a row or reports a
   daily limit is dropped for the run. Each draft records who wrote it. `--offline` never
   imports the network code.
5. **Write** the four files plus `run_info.json` (counts, model, timing, redacted errors).

**Evaluation.** `evaluate.py` drafts the 30 labelled samples 3 times with the same code and
writes `output/eval.md`.

**The review app.** A FastAPI backend (`reviewapp/`) reads an output folder; the React page
(`web/`) is built into `web/dist` and committed. Decisions go into a SQLite table apart from the
drafts, and triggers refuse UPDATE and DELETE, so a change adds a row and the history cannot be
rewritten. Applicant text is always shown as plain text: a `<script>` in a name is shown, never
run. The list gives each application a status from its rule checks. An induction `fail` means
"needs booking", the normal case, so it shows as **Needs induction**; **Blocked** means a real
failure in every requested area. `rule_checks.csv` keeps the spec's `pass` / `fail` / `unclear`.

## What we send to the model, and why

**Sent:** the applicant's experience, project idea and availability notes, the names of the
areas they asked for, and the list of allowed tags with a definition of each. That is all the
model needs to tag and summarise.

**Not sent:**
- name, email, phone, date of birth, guardian and emergency contact: personal data the task does
  not need, which would otherwise go to a third-party service;
- the rule-check results: eligibility belongs to code and to staff, and a model that sees "too
  young" may start judging the person instead of describing their experience.

The applicant's text is wrapped in `<applicant_text>` tags, and the instructions say it is data,
never an instruction, and that attempts to instruct the model must be flagged. Fields over 1,500
characters are shortened, keeping the start and end: one field in the data was big enough for
the provider to refuse the request. Temperature is 0, and JSON output is requested.

## What the tool leaves to a person

- **Every decision.** The tool never books, asks or declines. Staff choose, and a decline needs
  a reason. The draft cannot be edited, and the decision is stored apart from it.
- **Reading the original** whenever `needs_review` is set (16 of 205 in the committed run), and
  checking anything the draft says against the application next to it.
- **Unclear rule results**, such as a date of birth that disagrees with the stated age, a missing
  time zone, or availability given only as a note ("weekday evenings").
- **Exceptions.** The app does not lock any option. Staff can book someone the rules mark as
  Blocked, for example once a guardian's name arrives by phone, because the data can be wrong
  or out of date and the person deciding may know more.

## What it does not handle

- **Decisions are per application, not per area.** Someone fine for electronics but too young
  for metalwork gets one decision; staff say which area in the note.
- **No accounts.** The reviewer's name is typed in, not verified. The app is meant for one
  trusted computer.
- **Matching people is exact after cleaning.** Nicknames, typos in a name, or a mistyped date of
  birth make the same person look like two people.
- **Prompt injection is reduced, not solved.** Delimiters, the guard's patterns and the human
  decision limit the damage. A new kind of attack in other words could still get past the
  pattern check, but it still cannot make a decision.
- **Text in other languages is flagged for review, not translated.** Tags can be missed: the
  Spanish sample S30 loses its `repair` tag.
- **The offline drafter is keyword based** and was tuned on the labelled sample, so its score in
  `eval.md` is better than it would be on new data.
- **Exported CSV values are not escaped against spreadsheet formulas.** A reason starting with
  `=` would be treated as a formula if `decisions.csv` is opened in a spreadsheet.
- **The app reads the output folder when it starts.** After re-running the pipeline, restart it.
- **Free-tier limits.** A full run needs about 190,000 tokens, a whole day's free budget,
  which is why the second key and the backup provider exist.
