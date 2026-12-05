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


def make_clients(offline, with_fallback=True):
    """LLM clients to try in order: main, then second key, then backup; [] means offline.

    With --offline we return [] BEFORE importing anything network-related, so offline
    mode cannot make a network call and never reads a key. Otherwise we read
    LLM_BASE_URL / LLM_MODEL / LLM_API_KEY (from the environment, or a local .env file),
    plus two optional extras: LLM_API_KEY_2 (a second key for the same model) and a backup
    provider LLM_FALLBACK_BASE_URL / LLM_FALLBACK_MODEL / LLM_FALLBACK_API_KEY.
    with_fallback=False leaves out the backup provider (a different model) but keeps key 2.
    """
    if offline:
        return []
    from dotenv import load_dotenv  # imported here on purpose: not needed offline
    from .drafting.llm import LLMClient, load_config

    load_dotenv()  # fills in missing variables from .env; real environment variables win
    config, missing = load_config()
    if missing:
        print(f"warning: {', '.join(missing)} not set; drafting offline instead "
              f"(use --offline to silence this)", file=sys.stderr)
        return []
    clients = [LLMClient(config["base_url"], config["model"], config["api_key"])]
    # Optional second key for the SAME provider and model: it takes over when the first
    # key reaches its daily limit. Same model, so drafts and scores stay comparable.
    second_key = os.environ.get("LLM_API_KEY_2", "").strip()
    if second_key:
        second = LLMClient(config["base_url"], config["model"], second_key)
        second.label = f"{config['model']} (key 2)"  # so log messages say which key stopped
        clients.append(second)
    backup, backup_missing = load_config("LLM_FALLBACK_")
    if with_fallback and not backup_missing:
        clients.append(LLMClient(backup["base_url"], backup["model"], backup["api_key"]))
    return clients


def name_of(client):
    """How a client is named in messages: its model, plus "(key 2)" for the second key."""
    return getattr(client, "label", client.model)


def backup_model(clients):
    """The backup provider's model: the first client with a different model than the main one.
    (Key 2 uses the same model, so it is not the backup.) "" when there is none."""
    return next((c.model for c in clients[1:] if c.model != clients[0].model), "") if clients else ""


MAX_FAILURES_IN_A_ROW = 3  # then stop calling that model: it is probably down or misconfigured


def draft_all(current, areas, clients):
    """One finished draft per current application, plus timing and errors.

    clients: models to try in order (main, then optional backup); [] = offline.
    Circuit breaker, per model: after 3 failures in a row (or one "daily limit used up"
    error) that model is not called again in this run; the next one takes over, and when
    none are left the rest are drafted offline (marked offline-fallback). Otherwise a dead
    endpoint would make a 200-application run take ~45 min.
    """
    drafts, seconds, errors = [], [], []
    failures_in_a_row = {id(c): 0 for c in clients}  # id(): one counter per client object
    for number, item in enumerate(current, start=1):
        usable = [c for c in clients if failures_in_a_row[id(c)] < MAX_FAILURES_IN_A_ROW]
        draft, took, failures = draft_one(item["app"], areas, usable)
        for client, err in failures:
            failures_in_a_row[id(client)] += 1
            if getattr(err, "stop_using_provider", False):  # e.g. tokens-per-day limit reached
                failures_in_a_row[id(client)] = MAX_FAILURES_IN_A_ROW
            if failures_in_a_row[id(client)] == MAX_FAILURES_IN_A_ROW:
                print(f"warning: stopped using {name_of(client)} for this run after: {err}", file=sys.stderr)
            errors.append(f"{draft['application_id']}: {name_of(client)}: {str(err) or type(err).__name__}")
        if len(failures) < len(usable):  # a model wrote the draft: its count starts again
            failures_in_a_row[id(usable[len(failures)])] = 0
        if clients and not usable:  # models exist but all were switched off: still a fallback
            draft["drafted_by"] = "offline-fallback"
            errors.append(f"{draft['application_id']}: every model skipped after repeated failures")
        drafts.append(draft)
        seconds.append(took)
        if usable:
            by = draft["model"] if draft["drafted_by"] == "llm" else "offline (fallback)"
            print(f"  drafted {number}/{len(current)} ({took:.1f}s) by {by}", file=sys.stderr)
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
    clients = make_clients(args.offline)
    try:
        drafts, seconds, errors = draft_all(current, areas, clients)
    finally:
        for client in clients:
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
        "drafted_by_model": {c.model: sum(d["drafted_by"] == "llm" and d["model"] == c.model for d in drafts)
                             for c in clients},
    }
    run_info = {
        "input_dir": relative_input_path(input_dir, output_dir),
        "as_of": as_of.isoformat(),
        "offline": not clients,
        "model": clients[0].model if clients else "",
        "fallback_model": backup_model(clients),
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
        print(f"warning: {len(errors)} model failure(s); reasons in run_info.json", file=sys.stderr)
    return 0
