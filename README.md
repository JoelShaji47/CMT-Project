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

## Drafting with a language model

Without `--offline`, drafts are written by a language model through any
OpenAI-compatible chat completions API. Set three environment variables, or copy
`.env.example` to `.env` and fill it in (`.env` is never committed):

```bash
LLM_BASE_URL=https://api.groq.com/openai/v1
LLM_MODEL=llama-3.1-8b-instant
LLM_API_KEY=your-key
```

Then run:

```bash
python -m brasswork --input data --output output
```

- Real environment variables take priority over `.env`.
- If a setting is missing, the pipeline warns and drafts offline.
- If the model fails for one application (rate limit, bad reply), that application gets an
  offline draft marked `"drafted_by": "offline-fallback"`; after 3 failures in a row the rest
  are drafted offline so a broken endpoint cannot stall the run.
- `run_info.json` records the model, how many drafts each method wrote, timing and any errors.

## Tests

```bash
python -m pytest
```
