# Brasswork Makerspace: application review tool

Staff at Brasswork read every application before booking someone onto a safety induction.
This tool does the preparation: it validates the applications, removes repeat submissions,
checks every requested area against the rules, and asks a language model to draft a short
note for each one. Staff then read everything in a local web app and record their own
decision. **The model drafts. A person decides.** Nothing in this tool accepts or declines anyone.

- [DESIGN.md](DESIGN.md): how it works, what is sent to the model, what is left to a person, limits
- [AI_LOG.md](AI_LOG.md): how AI tools were used, and where they were wrong
- [CHANGELOG.md](CHANGELOG.md): changes per version (`v0.1`, `v1.0`)
- Screen recording of the review app: **VIDEO_LINK_HERE**

## Quick start

Requires Python 3.11 or newer. Node is **not** needed.

```bash
git clone https://github.com/JoelShaji47/CMT-Project.git
cd CMT-Project
python -m venv .venv
# Windows:      .venv\Scripts\activate
# macOS/Linux:  source .venv/bin/activate
pip install -r requirements.txt

python -m brasswork --input data --output output --offline   # 1. the pipeline, no model needed
python -m reviewapp --output output                           # 2. the review app
```

The second command opens <http://127.0.0.1:8000>. Stop it with `Ctrl+C`.

## 1. The pipeline

```bash
python -m brasswork --input <data folder> --output <output folder> [--offline]
```

- `--input`: a folder with `applications.jsonl` and `areas.json`
- `--output`: where the results go (created if missing)
- `--offline`: draft without a language model. No network calls and no key are needed, and
  every file is still written.

| File | Contents |
|---|---|
| `rejected.csv` | `line_number, application_id, reason` for every line that could not be used |
| `superseded.csv` | `application_id, replaced_by` for earlier submissions of people who applied again |
| `rule_checks.csv` | `application_id, area_id, check, result, detail`: `area_open`, `age`, `induction` and `availability` for every requested area, each `pass`, `fail` or `unclear` |
| `drafts.jsonl` | one draft note per current application |
| `run_info.json` | the input folder, the model, counts and timing (read by the review app) |

One bad line never stops the run: it is written to `rejected.csv` with the reason.

## 2. Drafting with a language model

Without `--offline`, the drafts are written by a model through any OpenAI-compatible chat
completions API. Set three environment variables, or copy `.env.example` to `.env` and fill it
in (`.env` is ignored by git, and real environment variables take priority over it):

```bash
LLM_BASE_URL=https://api.groq.com/openai/v1     # or e.g. http://localhost:11434/v1 for Ollama
LLM_MODEL=qwen/qwen3.8-27b
LLM_API_KEY=your-key                            # can be left empty for local runtimes
```

```bash
python -m brasswork --input data --output output
```

- If a setting is missing, the pipeline warns and drafts offline instead.
- Each draft says who wrote it: `"drafted_by": "llm"` with the model name, `"offline"`, or
  `"offline-fallback"` when the model failed for that application.
- A model that fails 3 times in a row, or reports a daily limit, is not called again in that
  run, so a broken endpoint cannot stall it. Rate limits are waited out, replies cut off by the
  token limit are retried with more room, and very long fields are shortened before sending.
- Optional extras in `.env.example`: `LLM_API_KEY_2`, a second key for the same model, used when
  the first one reaches its daily limit; and `LLM_FALLBACK_*`, a backup provider tried after that.

### Model used for the committed results

The files in [`output/`](output/) come from one run with **`qwen/qwen3.8-27b`** on the
**Groq** free tier (hosted, not local). All 205 drafts were written by that model: none fell
back to offline. Halfway through, the first API key reached its daily token limit and a second
key for the same model took over. The run took about 12 seconds per draft, mostly waiting for
the free tier's per-minute limits. See `output/run_info.json` for the details.

## 3. Evaluation

```bash
python evaluate.py              # model + offline drafter, 3 runs each -> output/eval.md
python evaluate.py --offline    # offline drafter only, no network
python evaluate.py --resume     # continue an interrupted run; finished runs are kept
```

Other options: `--sample <file>` (default `data/labelled_sample.jsonl`), `--output <file>`,
`--runs <n>`. The script drafts the 30 hand-labelled applications with the same code as the
pipeline and reports how well the tags and "needs a person" flags match the staff member's,
which cases go wrong, how much the results change between runs, and how long a draft takes.
Every number in [`output/eval.md`](output/eval.md) is written by the script.

## 4. The review app

```bash
python -m reviewapp --output output
```

Options: `--input <data folder>` (default: the folder recorded in `run_info.json`, else
`./data`), `--db <file>` (default `<output>/decisions.db`), `--port 8000`, `--no-browser`.
The app only listens on your own computer.

- **Applications:** the list of current applications with search, filters and a status per
  application worked out from its rule checks:
  **Blocked** (a real failure in every requested area: area closed or unknown, too young, no
  time overlap), **Unclear** (something needs checking), **Needs induction** (everything passes
  except that no valid induction is on record) and **Ready**.
- **One application:** what the applicant wrote, the rule results per area exactly as in
  `rule_checks.csv`, and the model's draft, clearly labelled as a suggestion.
- **Decision:** book an induction, ask for more information, or decline with a reason. The
  decision is stored apart from the draft. Changing it adds a new entry, so the history is kept.
- **Rejected & superseded:** the lines that are not in the list, and why.
- **Export decisions.csv:** every decision ever recorded, with the columns
  `decision_id, application_id, decision, reason, note, reviewer, decided_at, is_current`.

To start again with no decisions, stop the app and delete `output/decisions.db`.

### Changing the page

The page is built into `web/dist`, which is committed, so running the app needs no Node.
To change it, install Node 18 or newer, then:

```bash
cd web
npm ci          # install the exact library versions in package-lock.json
npm run dev     # live-reloading page on http://localhost:5173 (keep the Python app running)
npm run build   # rebuild web/dist, then commit it
```

## Tests

```bash
python -m pytest
```

The tests cover every data quirk the pipeline handles, the model client (with a fake server,
no network), the evaluation maths and the review app's API.

## Repository layout

```
brasswork/     the pipeline: loader, dedupe, rules, time windows, drafting (prompt, client, guard, offline)
evaluate.py    the evaluation script
reviewapp/     the review app's Python backend (FastAPI + SQLite)
web/           the review app's page (React); web/dist is the built version
tests/         pytest tests
data/          the task files, unchanged
output/        results of a run with a model, and eval.md
```
