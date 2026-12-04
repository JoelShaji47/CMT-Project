"""Read applications.jsonl line by line and sort lines into "usable" and "rejected".

Rules from the data dictionary: a usable application has an application_id, an
applicant name, at least one way to contact them (email or phone) and at least one
requested area. Anything else goes to rejected.csv with a reason. One bad line never
stops the program: every line is handled inside its own try/except.
"""
import json
import re

from .normalize import clean_text

# Finds "application_id": "APP-123" inside a line that is not valid JSON.
_ID_IN_BROKEN_LINE = re.compile(r'"application_id"\s*:\s*"([^"]+)"')


def read_lines(path):
    """Return the file's lines as a list of strings.

    - "utf-8-sig" silently drops a byte-order mark (BOM) at the start of the file.
    - errors="replace" turns undecodable bytes into "?"-like characters instead of crashing.
    - We split on "\\n" only (not splitlines()), so line numbers match what an editor shows,
      and strip a trailing "\\r" so Windows line endings (CRLF) work too.
    """
    with open(path, "r", encoding="utf-8-sig", errors="replace", newline="") as f:
        text = f.read()
    lines = text.split("\n")
    if lines and lines[-1] == "":  # file ends with a newline: no real line after it
        lines.pop()
    return [line.rstrip("\r") for line in lines]


def problems_with(app):
    """Return a list of reasons why this parsed object is not usable (empty list = usable)."""
    problems = []
    if not clean_text(app.get("application_id")):
        problems.append("missing application_id")

    applicant = app.get("applicant")
    if not isinstance(applicant, dict):
        problems.append("missing applicant details")
        applicant = {}
    if not clean_text(applicant.get("name")):
        problems.append("missing applicant name")
    if not clean_text(applicant.get("email")) and not clean_text(applicant.get("phone")):
        problems.append("no way to contact the applicant (email and phone both empty)")

    areas = app.get("requested_areas")
    if not isinstance(areas, list) or not any(clean_text(a) for a in areas):
        problems.append("no requested areas")
    return problems


def load_applications(path):
    """Read every line. Returns (usable, rejected).

    usable:   list of {"line": line_number, "app": parsed_dict}
    rejected: list of {"line_number", "application_id", "reason"} rows for rejected.csv
    Line numbers count from 1. Blank lines are skipped (they are not applications).
    """
    usable, rejected = [], []
    first_line_of_id = {}  # application_id -> line where we first accepted it

    for number, line in enumerate(read_lines(path), start=1):
        if not line.strip():
            continue
        app_id = ""
        try:
            try:
                app = json.loads(line)
            except json.JSONDecodeError as err:
                # Still try to tell staff WHICH application this was.
                match = _ID_IN_BROKEN_LINE.search(line)
                guessed_id = match.group(1) if match else ""
                rejected.append(_reject(number, guessed_id, f"not valid JSON ({err.msg})"))
                continue
            if not isinstance(app, dict):
                rejected.append(_reject(number, "", "line is not a JSON object"))
                continue

            app_id = clean_text(app.get("application_id"))
            problems = problems_with(app)
            if problems:
                rejected.append(_reject(number, app_id, "; ".join(problems)))
                continue

            # application_id is "unique per submission": a repeat is a data error.
            if app_id in first_line_of_id:
                reason = f"duplicate application_id (first seen on line {first_line_of_id[app_id]})"
                rejected.append(_reject(number, app_id, reason))
                continue

            first_line_of_id[app_id] = number
            usable.append({"line": number, "app": app})
        except Exception as err:  # safety net: an unexpected shape must not stop the run
            rejected.append(_reject(number, app_id, f"could not process line ({type(err).__name__})"))

    return usable, rejected


def _reject(line_number, application_id, reason):
    return {"line_number": line_number, "application_id": application_id, "reason": reason}
