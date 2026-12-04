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
from .drafting.draft import draft_one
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


def make_client(offline):
    """An LLM client, or None for offline drafting.

    With --offline we return None BEFORE importing anything network-related, so offline
    mode cannot make a network call and never reads a key. Without --offline we read
    LLM_BASE_URL / LLM_MODEL / LLM_API_KEY (from the environment, or a local .env file).
    """
    if offline:
        return None
    from dotenv import load_dotenv  # imported here on purpose: not needed offline
    from .drafting.llm import LLMClient, load_config

    load_dotenv()  # fills in missing variables from .env; real environment variables win
    config, missing = load_config()
    if missing:
        print(f"warning: {', '.join(missing)} not set; drafting offline instead "
              f"(use --offline to silence this)", file=sys.stderr)
        return None
    return LLMClient(config["base_url"], config["model"], config["api_key"])


MAX_FAILURES_IN_A_ROW = 3  # then stop calling the model: it is probably down or misconfigured


def draft_all(current, areas, client):
    """One finished draft per current application, plus timing and errors.

    Circuit breaker: if the model fails 3 times in a row, the remaining applications are
    drafted offline straight away (marked offline-fallback) instead of each one waiting
    through retries. Otherwise a dead endpoint would make a 200-application run take ~45 min.
    """
    drafts, seconds, errors = [], [], []
    failures_in_a_row = 0
    for number, item in enumerate(current, start=1):
        use_model = client is not None and failures_in_a_row < MAX_FAILURES_IN_A_ROW
        draft, took, error = draft_one(item["app"], areas, client if use_model else None)
        if client is not None and not use_model:
            draft["drafted_by"] = "offline-fallback"
            error = "model skipped after repeated failures"
        if use_model:
            failures_in_a_row = failures_in_a_row + 1 if error else 0  # a success resets the count
            if failures_in_a_row == MAX_FAILURES_IN_A_ROW:
                print(f"warning: the model failed {MAX_FAILURES_IN_A_ROW} times in a row; "
                      f"drafting the rest offline", file=sys.stderr)
        drafts.append(draft)
        seconds.append(took)
        if error:
            errors.append(f"{draft['application_id']}: {error}")
        if use_model:
            print(f"  drafted {number}/{len(current)} ({took:.1f}s){' - fell back to offline' if error else ''}",
                  file=sys.stderr)
    return drafts, seconds, errors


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
    client = make_client(args.offline)
    try:
        drafts, seconds, errors = draft_all(current, areas, client)
    finally:
        if client is not None:
            client.close()

    write_csv(output_dir / "rejected.csv", REJECTED_COLUMNS, rejected)
    write_csv(output_dir / "superseded.csv", SUPERSEDED_COLUMNS, superseded)
    write_csv(output_dir / "rule_checks.csv", RULE_CHECK_COLUMNS, rule_rows)
    write_jsonl(output_dir / "drafts.jsonl", drafts)

    counts = {
        "lines_usable": len(usable), "rejected": len(rejected), "superseded": len(superseded),
        "current": len(current), "rule_checks": len(rule_rows), "drafts": len(drafts),
        "drafts_needing_review": sum(d["needs_review"] for d in drafts),
        "drafted_by": {kind: sum(d["drafted_by"] == kind for d in drafts)
                       for kind in ("llm", "offline", "offline-fallback")},
    }
    run_info = {
        "input_dir": relative_input_path(input_dir, output_dir),
        "as_of": as_of.isoformat(),
        "offline": client is None,
        "model": client.model if client is not None else "",
        "seconds_per_draft_mean": round(sum(seconds) / len(seconds), 3) if seconds else 0,
        "llm_errors": errors,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "counts": counts,
    }
    with open(output_dir / "run_info.json", "w", encoding="utf-8") as f:
        json.dump(run_info, f, indent=2)

    print(f"Read {len(usable) + len(rejected)} applications: {len(rejected)} rejected, "
          f"{len(superseded)} superseded, {len(current)} current.")
    print(f"Wrote {len(rule_rows)} rule checks and {len(drafts)} drafts "
          f"({counts['drafts_needing_review']} need a person to read the original) to {output_dir}/")
    print(f"Drafted by: {counts['drafted_by']}")
    if errors:
        print(f"warning: {len(errors)} draft(s) fell back to offline; reasons in run_info.json", file=sys.stderr)
    return 0
