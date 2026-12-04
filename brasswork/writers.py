"""Write output files with exact column orders.

CSV files are written as UTF-8 (so Hindi or emoji survive) with newline="" (otherwise
Windows adds an empty line between rows). The csv module quotes values containing commas.
"""
import csv
import json

REJECTED_COLUMNS = ["line_number", "application_id", "reason"]
SUPERSEDED_COLUMNS = ["application_id", "replaced_by"]
RULE_CHECK_COLUMNS = ["application_id", "area_id", "check", "result", "detail"]


def write_csv(path, columns, rows):
    """rows is a list of dicts; only the given columns are written, in that order."""
    with open(path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({col: row.get(col, "") for col in columns})


def write_jsonl(path, objects):
    """One JSON object per line. ensure_ascii=False keeps non-English text readable."""
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        for obj in objects:
            f.write(json.dumps(obj, ensure_ascii=False) + "\n")
