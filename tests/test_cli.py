"""End-to-end: run the whole pipeline the way a grader would."""
import csv
import json
import shutil
from pathlib import Path

from brasswork.cli import main

DATA = Path(__file__).resolve().parent.parent / "data"


def read_csv(path):
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def test_offline_run_on_real_data(tmp_path):
    out = tmp_path / "out"
    assert main(["--input", str(DATA), "--output", str(out), "--offline"]) == 0
    for name in ["rejected.csv", "superseded.csv", "rule_checks.csv", "drafts.jsonl", "run_info.json"]:
        assert (out / name).is_file()

    with open(out / "rejected.csv", encoding="utf-8") as f:
        assert f.readline().strip() == "line_number,application_id,reason"
    rejected = read_csv(out / "rejected.csv")
    assert [r["line_number"] for r in rejected] == ["38", "70", "116", "156"]

    superseded = read_csv(out / "superseded.csv")
    assert superseded == [{"application_id": "APP-76366", "replaced_by": "APP-24485"}]

    drafts = [json.loads(line) for line in open(out / "drafts.jsonl", encoding="utf-8")]
    ids = {d["application_id"] for d in drafts}
    assert len(drafts) == len(ids) == 205
    assert "APP-76366" not in ids and "APP-24485" in ids
    assert all(d["drafted_by"] == "offline" and d["model"] == "" for d in drafts)

    checks = read_csv(out / "rule_checks.csv")
    assert {c["application_id"] for c in checks} == ids
    assert {c["result"] for c in checks} <= {"pass", "fail", "unclear"}


def test_mangled_input_never_crashes(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    shutil.copy(DATA / "areas.json", data / "areas.json")
    lines = [
        "﻿" + json.dumps({"application_id": "A1", "applicant": {"name": "X", "phone": "1"},
                               "requested_areas": ["elec", "ELEC", "UNKNOWN"], "availability": "weekends",
                               "inductions": None, "experience": None}),
        json.dumps({"application_id": "A2", "applicant": "just a string", "requested_areas": ["WOOD"]}),
        "null", "42", "{{{", "",
        json.dumps({"application_id": "A3", "applicant": {"name": "Y", "email": "y@y", "date_of_birth": 19900101},
                    "requested_areas": ["METAL"], "availability": {"timezone": "Nowhere/City",
                    "windows": [{"day": 5, "from": "25:00", "to": "x"}, "junk"]}, "submitted_at": 12}),
    ]
    (data / "applications.jsonl").write_text("\r\n".join(lines), encoding="utf-8")
    out = tmp_path / "out"
    assert main(["--input", str(data), "--output", str(out), "--offline"]) == 0
    drafts = [json.loads(line) for line in open(out / "drafts.jsonl", encoding="utf-8")]
    assert sorted(d["application_id"] for d in drafts) == ["A1", "A3"]
    assert len(read_csv(out / "rejected.csv")) == 4  # A2, null, 42, {{{


def test_run_info_input_path_is_relative(tmp_path):
    out = tmp_path / "out"
    main(["--input", str(DATA), "--output", str(out), "--offline"])
    info = json.loads((out / "run_info.json").read_text(encoding="utf-8"))
    if DATA.drive.lower() == tmp_path.drive.lower():  # Windows can't relate different drives
        assert not Path(info["input_dir"]).is_absolute() and "\\" not in info["input_dir"]
