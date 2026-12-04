"""Command line: python -m brasswork --input <data folder> --output <output folder> [--offline]

Steps:
  1. load + validate applications   -> rejected.csv
  2. keep each person's latest      -> superseded.csv
  3. rule checks (code only)        -> rule_checks.csv
  4. draft a note per application   -> drafts.jsonl
  5. run_info.json: where the input was and what happened (used by the review app)
"""
import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

from .dedupe import dedupe
from .drafting.guard import contact_signals, finalize, text_fields
from .drafting.offline import draft_offline
from .loader import load_applications
from .rules import check_application, load_areas
from .writers import (REJECTED_COLUMNS, RULE_CHECK_COLUMNS, SUPERSEDED_COLUMNS,
                      write_csv, write_jsonl)


def parse_args(argv=None):
    parser = argparse.ArgumentParser(prog="python -m brasswork",
                                     description="Validate, check and draft notes for makerspace applications.")
    parser.add_argument("--input", required=True, help="folder with applications.jsonl and areas.json")
    parser.add_argument("--output", required=True, help="folder to write results into (created if missing)")
    parser.add_argument("--offline", action="store_true",
                        help="draft without a language model: no network calls, no API key needed")
    return parser.parse_args(argv)


def relative_input_path(input_dir, output_dir):
    """Input folder as seen from the output folder (e.g. '../data'), with forward slashes,
    so a committed output/ still works on another computer. Absolute if that's impossible
    (on Windows, different drives have no relative path)."""
    try:
        return Path(os.path.relpath(input_dir.resolve(), output_dir.resolve())).as_posix()
    except ValueError:
        return input_dir.resolve().as_posix()


def draft_all(current, areas, offline):
    """One finished draft per current application."""
    drafts = []
    for item in current:
        app = item["app"]
        fields = text_fields(app)
        raw = draft_offline(app, fields, areas)
        drafts.append(finalize(raw, fields, set(areas), drafted_by="offline", extra_reasons=contact_signals(app)))
    return drafts


def main(argv=None):
    args = parse_args(argv)
    input_dir, output_dir = Path(args.input), Path(args.output)
    applications_path = input_dir / "applications.jsonl"
    if not applications_path.is_file():
        print(f"error: {applications_path} not found", file=sys.stderr)
        return 2
    output_dir.mkdir(parents=True, exist_ok=True)

    # 1. Load and validate.
    usable, rejected = load_applications(applications_path)
    # 2. Keep each person's latest submission.
    current, superseded = dedupe(usable)
    # 3. Rule checks.
    areas, as_of, slot_zone, areas_error = load_areas(input_dir / "areas.json")
    if areas_error:
        print(f"warning: {areas_error}; area checks will be 'unclear'", file=sys.stderr)
    rule_rows = []
    for item in current:
        rule_rows.extend(check_application(item["app"], areas, as_of, slot_zone, areas_error))
    # 4. Drafts.
    if not args.offline:
        print("note: language-model drafting is not available yet; drafting offline", file=sys.stderr)
    drafts = draft_all(current, areas, offline=True)

    write_csv(output_dir / "rejected.csv", REJECTED_COLUMNS, rejected)
    write_csv(output_dir / "superseded.csv", SUPERSEDED_COLUMNS, superseded)
    write_csv(output_dir / "rule_checks.csv", RULE_CHECK_COLUMNS, rule_rows)
    write_jsonl(output_dir / "drafts.jsonl", drafts)

    counts = {
        "lines_usable": len(usable), "rejected": len(rejected), "superseded": len(superseded),
        "current": len(current), "rule_checks": len(rule_rows), "drafts": len(drafts),
        "drafts_needing_review": sum(d["needs_review"] for d in drafts),
    }
    run_info = {
        "input_dir": relative_input_path(input_dir, output_dir),
        "as_of": as_of.isoformat(),
        "offline": True,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "counts": counts,
    }
    with open(output_dir / "run_info.json", "w", encoding="utf-8") as f:
        json.dump(run_info, f, indent=2)

    print(f"Read {len(usable) + len(rejected)} applications: {len(rejected)} rejected, "
          f"{len(superseded)} superseded, {len(current)} current.")
    print(f"Wrote {len(rule_rows)} rule checks and {len(drafts)} drafts "
          f"({counts['drafts_needing_review']} need a person to read the original) to {output_dir}/")
    return 0
