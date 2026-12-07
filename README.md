# Brasswork Makerspace: application review tool

A pipeline and review app for Brasswork Makerspace induction applications. The pipeline
validates applications, removes repeat submissions, checks each requested area against the
rules, and has a language model draft a short note per application. Staff review the results
in a local web app and record the decision. The tool itself never accepts or declines anyone.

- [DESIGN.md](DESIGN.md): design, data sent to the model, limitations
- [AI_LOG.md](AI_LOG.md): use of AI tools
- [CHANGELOG.md](CHANGELOG.md): release notes
- Screen recording: [CMTPL demo (Google Drive)](https://drive.google.com/file/d/1cWpX-HzBWDyH-eX2GoC3Rpe2RSsLGIV_/view?usp=sharing)

## Setup

Requires Python 3.11+. Node is not required.

```bash
git clone https://github.com/JoelShaji47/CMT-Project.git
cd CMT-Project
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## Pipeline

```bash
python -m brasswork --input data --output out_offline --offline
```

The `output/` folder already holds the committed results of a model run, so write new runs to a
different folder such as `out_offline` to keep them.

| Argument | Description |
|---|---|
| `--input` | Folder containing `applications.jsonl` and `areas.json` |
| `--output` | Folder for the results (created if missing) |
| `--offline` | Draft without a language model, with no network access or API key needed |

Output files:

| File | Contents |
|---|---|
| `rejected.csv` | Lines that could not be used, with the reason |
| `superseded.csv` | Earlier submissions replaced by a newer one from the same person |
| `rule_checks.csv` | `area_open`, `age`, `induction` and `availability` results per requested area (`pass` / `fail` / `unclear`) |
| `drafts.jsonl` | One draft note per current application |
| `run_info.json` | Run metadata: model, counts, timing, errors |

## Language model

Without `--offline`, drafts are written by any OpenAI-compatible chat completions endpoint.
Set these environment variables, or copy `.env.example` to `.env`:

```bash
LLM_BASE_URL=https://api.groq.com/openai/v1
LLM_MODEL=qwen/qwen3.8-27b
LLM_API_KEY=your-key
```

Then run the pipeline without `--offline`:

```bash
python -m brasswork --input data --output out_model
```

If the model fails for an application, that
application is drafted offline and marked `offline-fallback`, so the run always completes.
`.env.example` also lists optional settings for a second API key and a backup provider.

**Model used for the committed results:** `qwen/qwen3.8-27b` on the Groq free tier. All 205
drafts in [`output/`](output/) were written by the model (none fell back to offline).

## Evaluation

```bash
python evaluate.py              # 3 runs of the model and the offline drafter
python evaluate.py --runs 1     # quicker and cheaper, but stability needs 2 or more runs
python evaluate.py --offline    # offline drafter only
python evaluate.py --resume     # continue an interrupted run
```

Scores the drafts against the 30 labelled samples in `data/labelled_sample.jsonl` and writes
[`output/eval.md`](output/eval.md), which reports tag accuracy, `needs_review` accuracy,
failing cases, stability across runs and time per draft. Three runs use about 85,000 tokens.

## Review app

```bash
python -m reviewapp --output output         # the committed model results
python -m reviewapp --output out_offline    # or the results of your own run
```

Opens the app at <http://127.0.0.1:8000>. Use `--port` to choose another port and
`--no-browser` to skip opening a browser tab.

- **Applications:** search and filter the current applications. Each one has a status based on
  its rule checks (Blocked, Unclear, Needs induction or Ready).
- **Application view:** the original application, its rule results and the model's draft,
  labelled as a draft.
- **Decision:** book an induction, ask for more information, or decline with a reason.
  Decisions are stored separately from the drafts, and every change is kept in the history.
- **Rejected & superseded:** the lines left out of the review list, and why.
- **Export:** download all decisions as `decisions.csv`.

Decisions are saved in `output/decisions.db`. Delete it to start over.

The page is prebuilt in `web/dist`, so Node is not needed to run the app.

## Tests

```bash
python -m pytest
```
