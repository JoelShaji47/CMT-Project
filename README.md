# Brasswork Makerspace: application review helper

A command-line pipeline that reads makerspace applications, checks them against the rules in
`areas.json`, and drafts a short note for each one. **The tool drafts; a person decides.**
Nothing here accepts or declines an applicant.

## Setup

Requires Python 3.11+.

```bash
python -m venv .venv
# Windows:      .venv\Scripts\activate
# macOS/Linux:  source .venv/bin/activate
pip install -r requirements.txt
```

## Run the pipeline

```bash
python -m brasswork --input data --output output --offline
```

- `--input`: folder containing `applications.jsonl` and `areas.json`
- `--output`: folder for the results (created if missing)
- `--offline`: draft without a language model: no network calls, no API key needed

It writes:

| File | Contents |
|---|---|
| `rejected.csv` | lines that could not be used, with the line number and reason |
| `superseded.csv` | earlier submissions from people who applied again, and the submission that replaced them |
| `rule_checks.csv` | `area_open`, `age`, `induction`, `availability` per requested area: `pass` / `fail` / `unclear` |
| `drafts.jsonl` | one draft note per current application |
| `run_info.json` | where the input came from and counts (used by the review app) |

## Tests

```bash
python -m pytest
```
