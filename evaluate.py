"""Measure the drafting step against the staff member's hand-tagged sample.

    python evaluate.py                       # model (if LLM_* is set) + offline baseline, 3 runs
    python evaluate.py --offline             # offline drafter only, no network
    python evaluate.py --runs 5 --sample data/labelled_sample.jsonl --output output/eval.md

For each drafter, every sample is drafted --runs times with the SAME code the pipeline uses
(brasswork.cli.draft_all -> draft_one), then compared with the staff member's labels.
It reports (all numbers are computed here, none typed in):
  1. agreement on tags and on needs_review
  2. which cases go wrong
  3. how much results change between runs
  4. how long a draft takes
Raw results for every draft are saved next to the report (eval_results.jsonl).
"""
import argparse
import json
import statistics
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from brasswork.cli import draft_all, make_clients
from brasswork.drafting.guard import ALLOWED_TAGS


# ---------- loading ----------

def load_sample(path):
    """Labelled samples, turned into application-shaped dicts the drafters understand."""
    samples = []
    with open(path, encoding="utf-8-sig") as f:
        for line in f:
            if not line.strip():
                continue
            record = json.loads(line)
            samples.append({
                "id": record["sample_id"],
                "expected_tags": sorted(record.get("expected_tags") or []),
                "expected_review": bool(record.get("expected_needs_review")),
                "app": {"application_id": record["sample_id"], "experience": record.get("experience", ""),
                        "project_idea": record.get("project_idea", ""), "requested_areas": [],
                        "availability": {"notes": ""}},
            })
    return samples


# ---------- running ----------

def run_drafter(samples, clients, runs, finished=None, on_run_done=None):
    """Draft every sample `runs` times. Returns a list of runs; each run is a list of
    {"id", "tags", "review", "seconds", "drafted_by", "error"} in sample order.

    clients:     model clients to try in order (key 1, key 2); empty or None = offline drafter
    finished:    runs already done earlier (from --resume); only the missing ones are drafted
    on_run_done: called with (run_number, results) after each new run, so results are saved
                 straight away and an interruption loses at most the run in progress
    """
    all_runs = list(finished or [])[:runs]
    for number in range(len(all_runs) + 1, runs + 1):
        if clients:
            print(f"run {number}/{runs} with {clients[0].model}", file=sys.stderr)
        drafts, seconds, _ = draft_all([{"app": s["app"]} for s in samples], {}, list(clients or []))
        results = [{"id": s["id"], "tags": sorted(d["tags"]), "review": d["needs_review"],
                    "seconds": t, "drafted_by": d["drafted_by"],
                    "error": d["drafted_by"] == "offline-fallback"}
                   for s, d, t in zip(samples, drafts, seconds)]
        all_runs.append(results)
        if on_run_done:
            on_run_done(number, results)
    return all_runs


def load_finished_runs(raw_path, drafter, sample_count):
    """Complete runs saved earlier for this drafter (used by --resume).

    A run counts only if it is complete AND no draft fell back to offline: a run cut short
    by a rate limit would otherwise be reused and score the offline drafter as the model.
    """
    if not Path(raw_path).is_file():
        return []
    by_run = {}
    with open(raw_path, encoding="utf-8") as f:
        for line in f:
            record = json.loads(line)
            if record.get("drafter") == drafter:
                by_run.setdefault(record["run"], []).append(record)
    finished = []
    for number in sorted(by_run):
        run = by_run[number]
        if number != len(finished) + 1 or len(run) != sample_count or any(r["error"] for r in run):
            break  # only use runs 1, 2, 3... that are complete and clean
        finished.append([{k: r[k] for k in ("id", "tags", "review", "seconds", "drafted_by", "error")}
                         for r in run])
    return finished


# ---------- scoring ----------

def ratio(part, whole):
    return part / whole if whole else 0.0


def score(samples, all_runs):
    """Every metric for one drafter, pooled over all runs."""
    expected = {s["id"]: s for s in samples}
    results = [r for run in all_runs for r in run]
    n = len(results)

    exact = sum(r["tags"] == expected[r["id"]]["expected_tags"] for r in results)
    tp, fp, fn = Counter(), Counter(), Counter()
    for r in results:
        got, want = set(r["tags"]), set(expected[r["id"]]["expected_tags"])
        for tag in got & want:
            tp[tag] += 1
        for tag in got - want:
            fp[tag] += 1
        for tag in want - got:
            fn[tag] += 1
    per_tag = {}
    for tag in ALLOWED_TAGS:
        p, rc = ratio(tp[tag], tp[tag] + fp[tag]), ratio(tp[tag], tp[tag] + fn[tag])
        per_tag[tag] = {"tp": tp[tag], "fp": fp[tag], "fn": fn[tag], "precision": p, "recall": rc,
                        "f1": ratio(2 * p * rc, p + rc), "support": tp[tag] + fn[tag]}
    TP, FP, FN = sum(tp.values()), sum(fp.values()), sum(fn.values())
    micro_p, micro_r = ratio(TP, TP + FP), ratio(TP, TP + FN)

    confusion = Counter((expected[r["id"]]["expected_review"], r["review"]) for r in results)
    rtp, rfp, rfn = confusion[(True, True)], confusion[(False, True)], confusion[(True, False)]

    # Stability: did a sample get the same answer in every run?
    unstable = []
    for s in samples:
        tags_seen = [tuple(run[i]["tags"]) for run in all_runs for i, r in enumerate(run) if r["id"] == s["id"]]
        review_seen = [run[i]["review"] for run in all_runs for i, r in enumerate(run) if r["id"] == s["id"]]
        if len(set(tags_seen)) > 1 or len(set(review_seen)) > 1:
            unstable.append({"id": s["id"], "tags": [list(t) for t in tags_seen], "review": review_seen})

    # Failing cases: samples wrong in at least one run.
    failures = []
    for s in samples:
        mine = [r for r in results if r["id"] == s["id"]]
        wrong_tags = sum(r["tags"] != s["expected_tags"] for r in mine)
        wrong_review = sum(r["review"] != s["expected_review"] for r in mine)
        if wrong_tags or wrong_review:
            got = Counter(tuple(r["tags"]) for r in mine).most_common(1)[0][0]
            failures.append({"id": s["id"], "wrong_tags": wrong_tags, "wrong_review": wrong_review,
                             "runs": len(mine), "expected_tags": s["expected_tags"], "got_tags": list(got),
                             "expected_review": s["expected_review"],
                             "got_review": Counter(r["review"] for r in mine).most_common(1)[0][0],
                             "text": (s["app"]["experience"] + " | " + s["app"]["project_idea"]).strip(" |")})

    seconds = sorted(r["seconds"] for r in results)
    return {
        "drafts": n, "runs": len(all_runs),
        "fallbacks": sum(r["error"] for r in results),
        "tags_exact": ratio(exact, n), "tags_exact_count": exact,
        "micro_precision": micro_p, "micro_recall": micro_r, "micro_f1": ratio(2 * micro_p * micro_r, micro_p + micro_r),
        "per_tag": per_tag,
        "review_accuracy": ratio(confusion[(True, True)] + confusion[(False, False)], n),
        "review_precision": ratio(rtp, rtp + rfp), "review_recall": ratio(rtp, rtp + rfn),
        "confusion": {"tp": rtp, "fp": rfp, "fn": rfn, "tn": confusion[(False, False)]},
        "stable_count": len(samples) - len(unstable), "samples": len(samples), "unstable": unstable,
        "failures": failures,
        "seconds_mean": statistics.mean(seconds) if seconds else 0.0,
        "seconds_median": statistics.median(seconds) if seconds else 0.0,
        "seconds_p95": seconds[max(0, -(-len(seconds) * 95 // 100) - 1)] if seconds else 0.0,  # nearest rank
        "seconds_max": seconds[-1] if seconds else 0.0,
    }


# ---------- report ----------

def pct(x):
    return f"{100 * x:.1f}%"


def section(name, s):
    lines = [f"## {name}", ""]
    if s["fallbacks"]:
        lines += [f"> Note: {s['fallbacks']} of {s['drafts']} drafts fell back to the offline drafter "
                  f"because the model failed; they are included in the numbers below, so these numbers "
                  f"partly measure the offline drafter. Re-run with `--resume` when the provider is "
                  f"available: runs with fallbacks are redone.", ""]
    lines += [
        "### 1. Agreement with the staff member",
        "",
        "| Measure | Value |", "|---|---|",
        f"| Tags exactly right | {pct(s['tags_exact'])} ({s['tags_exact_count']} of {s['drafts']} drafts) |",
        f"| Tag precision (micro) | {pct(s['micro_precision'])} |",
        f"| Tag recall (micro) | {pct(s['micro_recall'])} |",
        f"| Tag F1 (micro) | {pct(s['micro_f1'])} |",
        f"| needs_review accuracy | {pct(s['review_accuracy'])} |",
        f"| needs_review precision | {pct(s['review_precision'])} |",
        f"| needs_review recall | {pct(s['review_recall'])} |",
        "",
        "needs_review confusion (all runs pooled):",
        "",
        "| | staff: needs review | staff: no review |", "|---|---|---|",
        f"| **drafted: needs review** | {s['confusion']['tp']} | {s['confusion']['fp']} |",
        f"| **drafted: no review** | {s['confusion']['fn']} | {s['confusion']['tn']} |",
        "",
        "Per tag (all runs pooled):",
        "",
        "| Tag | Support | Precision | Recall | F1 | False + | False - |", "|---|---|---|---|---|---|---|",
    ]
    for tag, t in s["per_tag"].items():
        if t["support"] == 0 and t["fp"] == 0:  # tag never expected and never guessed: nothing to measure
            lines.append(f"| {tag} | 0 | n/a | n/a | n/a | 0 | 0 |")
            continue
        lines.append(f"| {tag} | {t['support']} | {pct(t['precision'])} | {pct(t['recall'])} | {pct(t['f1'])} "
                     f"| {t['fp']} | {t['fn']} |")
    lines += ["", "### 2. Cases that go wrong", ""]
    if s["failures"]:
        lines += ["| Sample | Wrong (tags / review) | Expected tags | Got (most common) | Expected review | Got | Text |",
                  "|---|---|---|---|---|---|---|"]
        for f in s["failures"]:
            text = f["text"].replace("|", "/")
            text = text if len(text) <= 90 else text[:87] + "..."
            lines.append(f"| {f['id']} | {f['wrong_tags']}/{f['runs']} · {f['wrong_review']}/{f['runs']} "
                         f"| {', '.join(f['expected_tags']) or '-'} | {', '.join(f['got_tags']) or '-'} "
                         f"| {f['expected_review']} | {f['got_review']} | {text} |")
    else:
        lines.append("None: every sample matched in every run.")
    lines += ["", "### 3. Change between runs", "",
              f"{s['stable_count']} of {s['samples']} samples ({pct(ratio(s['stable_count'], s['samples']))}) "
              f"got identical tags and needs_review in all {s['runs']} runs.", ""]
    if s["unstable"]:
        lines += ["| Sample | Tags per run | needs_review per run |", "|---|---|---|"]
        for u in s["unstable"]:
            tags = " / ".join(", ".join(t) or "-" for t in u["tags"])
            lines.append(f"| {u['id']} | {tags} | {' / '.join(str(r) for r in u['review'])} |")
        lines.append("")
    lines += ["### 4. Time per draft", "",
              "| Mean | Median | 95th percentile | Max |", "|---|---|---|---|",
              f"| {s['seconds_mean']:.2f} s | {s['seconds_median']:.2f} s | {s['seconds_p95']:.2f} s "
              f"| {s['seconds_max']:.2f} s |", ""]
    return lines


def write_report(path, sample_path, runs, sections, model_note):
    lines = ["# Drafting evaluation", "",
             f"Generated by `evaluate.py` on {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC. "
             f"Every number below is computed by the script.", "",
             f"- Sample: `{sample_path}` ({sections[0][1]['samples']} hand-labelled applications)",
             f"- Runs per drafter: {runs}",
             f"- {model_note}"]
    if len(sections) > 1:
        lines.append("- The model's time per draft includes waiting for the provider's rate limits.")
    lines.append("")
    if len(sections) > 1:
        lines += ["## Summary", "", "| Drafter | Tags exact | Tag F1 | needs_review accuracy | Stable | Mean time |",
                  "|---|---|---|---|---|---|"]
        for name, s in sections:
            lines.append(f"| {name} | {pct(s['tags_exact'])} | {pct(s['micro_f1'])} | {pct(s['review_accuracy'])} "
                         f"| {s['stable_count']}/{s['samples']} | {s['seconds_mean']:.2f} s |")
        lines.append("")
    for name, s in sections:
        lines += section(name, s)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Evaluate drafting against the labelled sample.")
    parser.add_argument("--sample", default="data/labelled_sample.jsonl")
    parser.add_argument("--output", default="output/eval.md")
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--offline", action="store_true", help="evaluate only the offline drafter (no network)")
    parser.add_argument("--resume", action="store_true",
                        help="reuse complete model runs already saved in eval_results.jsonl")
    args = parser.parse_args(argv)
    if args.runs < 1:
        parser.error("--runs must be at least 1")

    samples = load_sample(args.sample)
    raw_path = Path(args.output).with_name("eval_results.jsonl")
    raw_path.parent.mkdir(parents=True, exist_ok=True)
    sections = []
    # Main model only: a backup provider (LLM_FALLBACK_*) would mix two models in one score.
    # A second key (LLM_API_KEY_2) is kept: it is the same model, only a second daily budget.
    clients = make_clients(args.offline, with_fallback=False)
    client = clients[0] if clients else None
    finished = load_finished_runs(raw_path, client.model, len(samples)) if (client and args.resume) else []
    if finished:
        print(f"resuming: {len(finished)} complete run(s) found for {client.model}", file=sys.stderr)

    # Start the raw file again with only the reused runs, then append each new run as it finishes.
    with open(raw_path, "w", encoding="utf-8") as f:
        for number, run in enumerate(finished, start=1):
            for r in run:
                f.write(json.dumps(dict(r, drafter=client.model, run=number), ensure_ascii=False) + "\n")

    def saver(drafter):
        def save(number, results):
            with open(raw_path, "a", encoding="utf-8") as f:
                for r in results:
                    f.write(json.dumps(dict(r, drafter=drafter, run=number), ensure_ascii=False) + "\n")
        return save

    if client is not None:
        try:
            model_runs = run_drafter(samples, clients, args.runs, finished, saver(client.model))
        finally:
            for c in clients:
                c.close()
        sections.append((f"Language model: `{client.model}`", score(samples, model_runs)))
        model_note = f"Model: `{client.model}` via `LLM_BASE_URL`"
    else:
        model_note = "Model: none (offline drafter only)"
    offline_runs = run_drafter(samples, [], args.runs, on_run_done=saver("offline"))
    sections.append(("Offline drafter (no model)", score(samples, offline_runs)))

    write_report(args.output, args.sample, args.runs, sections, model_note)
    for name, s in sections:
        print(f"{name}: tags exact {pct(s['tags_exact'])}, needs_review {pct(s['review_accuracy'])}, "
              f"stable {s['stable_count']}/{s['samples']}, mean {s['seconds_mean']:.2f}s")
    print(f"Wrote {args.output} and {raw_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
