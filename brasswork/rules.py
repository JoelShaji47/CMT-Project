"""Check each application against the rules in areas.json. Done by code, never by the model.

For every requested area we write rows for: area_open, age, induction, availability.
If the area is closed or unknown we write only the area_open row (spec).
Each result is "pass", "fail" or "unclear", with a plain-English detail for staff.
"unclear" means: the data is missing or contradictory, so a person has to look.
"""
import json
from datetime import date

from .normalize import clean_text
from .timewindows import as_slot, best_overlap, converted_windows, get_zone, parse_date

DEFAULT_AS_OF = date(2026, 12, 1)  # export date from the data dictionary
MIN_OVERLAP = 60  # minutes


# ---------- loading areas.json ----------

def load_areas(path):
    """Return (areas_by_id, as_of, slot_zone_name, error).

    areas_by_id keys are upper-case area ids, so 'elec' in an application still matches.
    If the file cannot be read we return no areas plus an error message; the pipeline
    keeps going and marks every area check as unclear instead of crashing.
    """
    try:
        with open(path, "r", encoding="utf-8-sig") as f:
            data = json.load(f)
        areas = {}
        for area in data.get("areas", []):
            if isinstance(area, dict) and clean_text(area.get("area_id")):
                areas[clean_text(area["area_id"]).upper()] = area
        as_of = parse_date(data.get("as_of")) or DEFAULT_AS_OF
        return areas, as_of, data.get("slot_timezone"), None
    except Exception as err:
        return {}, DEFAULT_AS_OF, None, f"areas.json could not be read ({type(err).__name__})"


# ---------- small helpers ----------

def years_between(born, on):
    """Whole years from born to on (an age)."""
    return on.year - born.year - ((on.month, on.day) < (born.month, born.day))


def add_twelve_months(day):
    """Same date one year later; 29 Feb becomes 28 Feb."""
    try:
        return day.replace(year=day.year + 1)
    except ValueError:
        return day.replace(year=day.year + 1, day=28)


def as_int(value):
    """stated_age may be 20, '20' or junk."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.strip().isdigit():
        return int(value.strip())
    return None


def row(app_id, area_id, check, result, detail):
    return {"application_id": app_id, "area_id": area_id, "check": check, "result": result, "detail": detail}


# ---------- the four checks ----------

def check_area_open(area, area_id, areas_error):
    if area is None:
        if areas_error:
            return "unclear", areas_error
        return "fail", f"unknown area '{area_id}' (not in areas.json)"
    status = clean_text(area.get("status")).lower()
    if status == "open":
        return "pass", f"{area.get('name', area_id)} is open"
    detail = f"{area.get('name', area_id)} is {status or 'not open'}"
    if area.get("closed_until"):
        detail += f" until {area['closed_until']}"
    if area.get("note"):
        detail += f". {area['note']}"
    return "fail", detail


def check_age(app, area, as_of):
    applicant = app.get("applicant") or {}
    min_age = as_int(area.get("min_age")) or 0
    guardian_below = as_int(area.get("guardian_below")) or 0
    born = parse_date(applicant.get("date_of_birth"))
    stated = as_int(applicant.get("stated_age"))

    if born is None or born > as_of:
        extra = f"; stated age {stated}" if stated is not None else ""
        return "unclear", f"no valid date of birth{extra}; cannot confirm minimum age {min_age}"

    age = years_between(born, as_of)
    if stated is not None:
        # The stated age was written when they applied, so a birthday since then is fine.
        submitted = parse_date(clean_text(app.get("submitted_at"))[:10]) or as_of
        if stated not in (age, years_between(born, submitted)):
            return "unclear", f"date of birth gives age {age} but stated age is {stated}; please check"

    if age < min_age:
        return "fail", f"age {age} is below the minimum age {min_age}"
    if age < guardian_below:
        guardian = app.get("guardian")
        guardian_name = clean_text(guardian.get("name")) if isinstance(guardian, dict) else ""
        if not guardian_name:
            return "fail", f"age {age}: under {guardian_below} needs a named guardian, none given"
        return "pass", f"age {age} (minimum {min_age}); guardian named: {guardian_name}"
    return "pass", f"age {age} (minimum {min_age})"


def check_induction(app, area, as_of):
    needed = clean_text(area.get("induction"))
    records = app.get("inductions")
    if records is None:
        records = []
    if not isinstance(records, list):
        return "unclear", "inductions field is not a list"

    dates, bad_dates = [], []
    for record in records:
        if not isinstance(record, dict) or clean_text(record.get("induction")).upper() != needed.upper():
            continue
        done = parse_date(record.get("completed_on"))
        if done is None or done > as_of:
            bad_dates.append(str(record.get("completed_on")))
        else:
            dates.append(done)

    if dates:
        latest = max(dates)
        expires = add_twelve_months(latest)
        if as_of < expires:
            return "pass", f"{needed} completed {latest}, valid until {expires}"
        if not bad_dates:
            return "fail", f"{needed} completed {latest} expired on {expires}; induction needed"
    if bad_dates:
        return "unclear", f"{needed} on record with an invalid or future date ({', '.join(bad_dates)})"
    return "fail", f"no {needed} on record; induction needed"


def check_availability(app, area, slot_zone_name, as_of):
    availability = app.get("availability")
    if not isinstance(availability, dict):
        return "unclear", "no availability given"
    notes = clean_text(availability.get("notes"))
    note_text = f" Notes: \"{notes}\"" if notes else ""
    windows = availability.get("windows")
    if not isinstance(windows, list) or not windows:
        return "unclear", f"no availability windows given.{note_text}"

    slot_zone = get_zone(slot_zone_name)
    if slot_zone is None:
        return "unclear", "area time zone missing or unknown in areas.json"
    slots = [s for s in (as_slot(raw) for raw in area.get("open_slots") or []) if s]

    zone_name = availability.get("timezone")
    zone = get_zone(zone_name)
    if zone is None:
        # We can't know when they mean. Say what it would be in the area's zone, as a hint.
        minutes, _, _, _ = best_overlap(windows, slot_zone, slots, slot_zone, as_of)
        what = "missing" if not clean_text(zone_name) else f"unknown ('{zone_name}')"
        return "unclear", (f"applicant time zone {what}; if they meant {slot_zone_name}, "
                           f"best overlap would be {minutes} min.{note_text}")

    minutes, window_text, slot_text, unusable = best_overlap(windows, zone, slots, slot_zone, as_of)
    if minutes >= MIN_OVERLAP:
        return "pass", f"{window_text} ({slot_zone_name}) overlaps open slot {slot_text} by {minutes} min"
    if unusable:
        return "unclear", f"{unusable} availability window(s) could not be read; best overlap {minutes} min.{note_text}"
    if minutes:
        return "fail", f"best overlap is only {minutes} min ({window_text} vs {slot_text} {slot_zone_name}); 60 needed"
    shown = ", ".join(converted_windows(windows, zone, slot_zone, as_of))
    return "fail", f"no overlap with open slots; applicant's windows in {slot_zone_name}: {shown}"


# ---------- putting it together ----------

def check_application(app, areas, as_of, slot_zone_name, areas_error=None):
    """All rule_checks.csv rows for one application, in requested-area order."""
    app_id = clean_text(app.get("application_id"))
    rows, seen = [], set()
    for raw_id in app.get("requested_areas") or []:
        area_id = clean_text(raw_id).upper()
        if not area_id or area_id in seen:  # skip blanks and repeats like ["ELEC", "ELEC"]
            continue
        seen.add(area_id)
        area = areas.get(area_id)
        result, detail = check_area_open(area, area_id, areas_error)
        rows.append(row(app_id, area_id, "area_open", result, detail))
        if result != "pass":  # closed or unknown area: only the area_open row
            continue
        for check, func in (("age", lambda: check_age(app, area, as_of)),
                            ("induction", lambda: check_induction(app, area, as_of)),
                            ("availability", lambda: check_availability(app, area, slot_zone_name, as_of))):
            try:
                result, detail = func()
            except Exception as err:  # odd data shape: a person must look, but never crash
                result, detail = "unclear", f"could not check ({type(err).__name__})"
            rows.append(row(app_id, area_id, check, result, detail))
    return rows
