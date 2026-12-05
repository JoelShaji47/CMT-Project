"""Load one pipeline run (the output folder) plus the original applications (the input folder).

The review app only READS these files. It never changes the pipeline's output: staff
decisions are stored separately (db.py).
"""
import csv
import json
from pathlib import Path

from brasswork.loader import load_applications
from brasswork.rules import load_areas


def read_json(path):
    """A JSON file as a dict, or {} if it is missing or broken."""
    try:
        with open(path, encoding="utf-8") as f:
            value = json.load(f)
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def read_jsonl(path):
    """One dict per non-blank line; [] if the file is missing."""
    if not Path(path).is_file():
        return []
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def read_csv(path):
    """Rows as dicts keyed by the header; [] if the file is missing."""
    if not Path(path).is_file():
        return []
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def find_input_dir(output_dir):
    """Where the original applications are, when --input is not given.

    1. run_info.json's input_dir, which is relative to the output folder (e.g. "../data"),
       so a committed output/ still works on another computer;
    2. ./data (the folder in this repository).
    Returns None if neither has an applications.jsonl.
    """
    output_dir = Path(output_dir)
    candidates = []
    saved = read_json(output_dir / "run_info.json").get("input_dir")
    if saved:
        path = Path(saved)
        candidates.append(path if path.is_absolute() else output_dir / path)
    candidates.append(Path("data"))
    for folder in candidates:
        if (folder / "applications.jsonl").is_file():
            return folder
    return None


def rule_status(checks):
    """One word for an application's rule results: any fail -> "fail", else any unclear
    -> "unclear", else "pass" ("none" if there are no checks)."""
    results = {c["result"] for c in checks}
    for word in ("fail", "unclear", "pass"):
        if word in results:
            return word
    return "none"


def load_run(output_dir, input_dir=None):
    """Everything the app shows, as plain dicts and lists.

    drafts:      [draft, ...] in pipeline order (one per current application)
    checks:      {application_id: [rule check rows]}
    apps:        {application_id: original application} (empty if the input folder is missing)
    replaced:    {application_id: [ids of earlier submissions it replaced]}
    """
    output_dir = Path(output_dir)
    drafts = read_jsonl(output_dir / "drafts.jsonl")
    checks = {}
    for row in read_csv(output_dir / "rule_checks.csv"):
        checks.setdefault(row["application_id"], []).append(row)
    superseded = read_csv(output_dir / "superseded.csv")
    replaced = {}
    for row in superseded:
        replaced.setdefault(row["replaced_by"], []).append(row["application_id"])

    apps, areas = {}, {}
    if input_dir is not None and (Path(input_dir) / "applications.jsonl").is_file():
        # Same loader as the pipeline, so an id means the same application in both.
        usable, _ = load_applications(Path(input_dir) / "applications.jsonl")
        apps = {str(item["app"].get("application_id", "")).strip(): item["app"] for item in usable}
        areas, _, _, _ = load_areas(Path(input_dir) / "areas.json")

    return {
        "run_info": read_json(output_dir / "run_info.json"),
        "drafts": drafts,
        "checks": checks,
        "apps": apps,
        "areas": {area_id: area.get("name", area_id) for area_id, area in areas.items()},
        "rejected": read_csv(output_dir / "rejected.csv"),
        "superseded": superseded,
        "replaced": replaced,
        "input_dir": str(input_dir) if input_dir is not None else "",
    }
