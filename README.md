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
LLM_MODEL=qwen/qwen3.8-27b
LLM_API_KEY=your-key
```

Then run:

```bash
python -m brasswork --input data --output output
```

- Real environment variables take priority over `.env`.
- If a setting is missing, the pipeline warns and drafts offline.
- Optional second key: `LLM_API_KEY_2` (same provider and model). When the first key reaches
  its daily limit, the second key carries on; the evaluation uses it too, since it is the same model.
- Optional backup provider: set `LLM_FALLBACK_BASE_URL`, `LLM_FALLBACK_MODEL` and
  `LLM_FALLBACK_API_KEY` (see `.env.example`). If the main model fails for an application,
  the backup is tried after both keys; each draft's `model` field says which model wrote it.
- Each model is switched off for the rest of the run after 3 failures in a row, or at once when
  the provider reports a daily limit. When no model is left, applications get an offline draft
  marked `"drafted_by": "offline-fallback"`, so a broken endpoint cannot stall the run.
- Replies cut off by the `max_tokens` limit (common with "thinking" models) are retried with a
  larger limit.
- `run_info.json` records the models, how many drafts each method and model wrote, timing and any errors.

## Evaluation

```bash
python evaluate.py              # data/labelled_sample.jsonl, 3 runs -> output/eval.md
python evaluate.py --offline    # offline drafter only, no network
python evaluate.py --resume     # continue an interrupted run (results saved per run)
```

The report compares the drafts with the staff labels (tags and `needs_review`), lists the cases
that go wrong, shows how much the output changes between runs, and the time per draft.
It uses the main model only (never the backup), plus the offline drafter as a baseline.

## Tests

```bash
python -m pytest
```
