"""The evaluation's scoring maths, checked on tiny hand-made results."""
import json

import evaluate


def sample(sid, tags, review):
    return {"id": sid, "expected_tags": sorted(tags), "expected_review": review,
            "app": {"application_id": sid, "experience": "x", "project_idea": "y"}}


def result(sid, tags, review, seconds=1.0, fallback=False):
    return {"id": sid, "tags": sorted(tags), "review": review, "seconds": seconds,
            "drafted_by": "offline-fallback" if fallback else "llm", "error": fallback}


SAMPLES = [sample("A", ["repair"], False), sample("B", ["software", "textiles"], False), sample("C", [], True)]


def test_perfect_and_stable():
    runs = [[result("A", ["repair"], False), result("B", ["software", "textiles"], False), result("C", [], True)]] * 2
    s = evaluate.score(SAMPLES, runs)
    assert s["tags_exact"] == 1.0 and s["review_accuracy"] == 1.0
    assert s["stable_count"] == 3 and s["failures"] == [] and s["unstable"] == []


def test_mistakes_instability_and_counts():
    run1 = [result("A", ["repair", "electronics"], False, 1), result("B", ["software"], False, 2),
            result("C", [], True, 3)]
    run2 = [result("A", ["repair"], False, 4), result("B", ["software"], True, 5),
            result("C", [], False, 6, fallback=True)]
    s = evaluate.score(SAMPLES, [run1, run2])
    assert s["drafts"] == 6 and s["fallbacks"] == 1
    assert s["tags_exact_count"] == 3  # A run2, C run1, C run2
    # tags pooled: TP = repair x2 + software x2 = 4; FP = electronics 1; FN = textiles x2
    assert round(s["micro_precision"], 4) == round(4 / 5, 4)
    assert round(s["micro_recall"], 4) == round(4 / 6, 4)
    assert s["per_tag"]["electronics"]["fp"] == 1 and s["per_tag"]["textiles"]["fn"] == 2
    assert s["confusion"] == {"tp": 1, "fp": 1, "fn": 1, "tn": 3}
    assert s["stable_count"] == 0  # A tags changed, B review changed, C review changed
    assert {f["id"] for f in s["failures"]} == {"A", "B", "C"}
    assert s["seconds_mean"] == 3.5 and s["seconds_max"] == 6 and s["seconds_median"] == 3.5
    assert s["seconds_p95"] == 6


def test_resume_uses_only_complete_runs_in_order(tmp_path):
    raw = tmp_path / "eval_results.jsonl"
    rows = []
    for run, count in ((1, 3), (2, 3), (3, 2)):  # run 3 was interrupted after 2 of 3 samples
        for sid in "ABC"[:count]:
            rows.append({"id": sid, "tags": [], "review": False, "seconds": 1, "drafted_by": "llm",
                         "error": False, "drafter": "m", "run": run})
    rows.append(dict(rows[0], drafter="offline"))  # other drafters are ignored
    raw.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    finished = evaluate.load_finished_runs(raw, "m", 3)
    assert len(finished) == 2 and all(len(run) == 3 for run in finished)
    assert evaluate.load_finished_runs(tmp_path / "missing.jsonl", "m", 3) == []

    calls = []
    runs = evaluate.run_drafter(SAMPLES, None, 3, finished, lambda n, r: calls.append(n))
    assert len(runs) == 3 and calls == [3]  # only the missing run 3 was drafted and saved


def test_offline_report_end_to_end(tmp_path):
    out = tmp_path / "eval.md"
    assert evaluate.main(["--offline", "--runs", "2", "--output", str(out)]) == 0
    text = out.read_text(encoding="utf-8")
    for heading in ["1. Agreement", "2. Cases that go wrong", "3. Change between runs", "4. Time per draft"]:
        assert heading in text
    assert "| laser_cutting | 0 | n/a |" in text
    raw = [json.loads(line) for line in open(tmp_path / "eval_results.jsonl", encoding="utf-8")]
    assert len(raw) == 60 and {r["run"] for r in raw} == {1, 2}


def test_resume_redoes_runs_with_fallbacks(tmp_path):
    """A run where the model hit its daily limit must not be reused as if it were a model run."""
    raw = tmp_path / "eval_results.jsonl"
    rows = [{"id": sid, "tags": [], "review": False, "seconds": 1, "drafted_by": "llm",
             "error": False, "drafter": "m", "run": 1} for sid in "ABC"]
    rows += [{"id": sid, "tags": [], "review": False, "seconds": 0, "drafted_by": "offline-fallback",
              "error": sid != "A", "drafter": "m", "run": 2} for sid in "ABC"]
    raw.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    assert len(evaluate.load_finished_runs(raw, "m", 3)) == 1  # run 2 had fallbacks: redo it
