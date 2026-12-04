"""Weekly time windows and the "at least 60 minutes overlap" check.

The idea, in plain words:
  1. Pick one real calendar week: the week containing the as_of date (1 Dec 2026).
  2. Turn every weekly window ("Sat 05:00-07:00 in Europe/London") into two real,
     time-zone-aware moments in that week. Python's zoneinfo then knows the exact offset
     for that date (including daylight saving time, if any).
  3. Convert the applicant's moments into the area's time zone and measure the overlap.

Details that matter:
  - A window like 21:00-00:00 ends the NEXT day (it crosses midnight).
  - Conversion can move a window to another day (Sun 23:00 in London is Mon 04:30 in India),
    so area slots are laid out for the week before and after as well.
"""
import re
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
_TIME = re.compile(r"^(\d{1,2}):(\d{2})$")


def get_zone(name):
    """ZoneInfo for an IANA name like 'Asia/Kolkata', or None if missing/unknown."""
    if not isinstance(name, str) or not name.strip():
        return None
    try:
        return ZoneInfo(name.strip())
    except (ZoneInfoNotFoundError, ValueError):
        return None


def day_index(day):
    """'Sat', 'saturday', ' SAT ' -> 5. Unknown -> None."""
    if not isinstance(day, str):
        return None
    short = day.strip().lower()[:3]
    return DAYS.index(short) if short in DAYS else None


def parse_time(text):
    """'09:30' -> (9, 30). '24:00' is allowed (end of day). Invalid -> None."""
    match = _TIME.match(text.strip()) if isinstance(text, str) else None
    if not match:
        return None
    hours, minutes = int(match.group(1)), int(match.group(2))
    if minutes > 59 or hours > 24 or (hours == 24 and minutes != 0):
        return None
    return hours, minutes


def week_start(as_of):
    """The Monday on or before the as_of date."""
    return as_of - timedelta(days=as_of.weekday())


def to_interval(day, start, end, zone, monday):
    """Turn one weekly window into (start_moment, end_moment), or None if it is unusable.

    day/start/end are the raw values ('Sat', '05:00', '07:00'); monday is a date.
    """
    index, t1, t2 = day_index(day), parse_time(start), parse_time(end)
    if index is None or t1 is None or t2 is None or zone is None:
        return None
    the_day = monday + timedelta(days=index)
    begin = datetime(the_day.year, the_day.month, the_day.day, tzinfo=zone) + timedelta(hours=t1[0], minutes=t1[1])
    finish = datetime(the_day.year, the_day.month, the_day.day, tzinfo=zone) + timedelta(hours=t2[0], minutes=t2[1])
    if finish <= begin:  # e.g. 21:00-00:00 crosses midnight: ends the next day
        finish += timedelta(days=1)
    return begin, finish


def overlap_minutes(a, b):
    """Minutes two (start, end) intervals share; 0 if they don't touch."""
    shared = min(a[1], b[1]) - max(a[0], b[0])
    return max(0, int(shared.total_seconds() // 60))


def describe(interval, zone):
    """'Sat 10:30-12:30' in the given zone (for detail text)."""
    s, e = interval[0].astimezone(zone), interval[1].astimezone(zone)
    return f"{DAYS[s.weekday()].title()} {s:%H:%M}-{e:%H:%M}"


def best_overlap(windows, applicant_zone, slots, slot_zone, as_of):
    """Find the best overlap between any applicant window and any area slot.

    windows: list of {"day","from","to"} in applicant_zone
    slots:   list of (day, from, to) in slot_zone
    Returns (minutes, applicant_text, slot_text, unusable_count).
    """
    monday = week_start(as_of)
    slot_intervals = []
    for shift in (-7, 0, 7):  # previous, this and next week, for windows that change day
        for slot in slots:
            interval = to_interval(*slot, slot_zone, monday + timedelta(days=shift))
            if interval:
                slot_intervals.append(interval)

    best = (0, "", "")
    unusable = 0
    for window in windows:
        if not isinstance(window, dict):
            unusable += 1
            continue
        interval = to_interval(window.get("day"), window.get("from"), window.get("to"), applicant_zone, monday)
        if interval is None:
            unusable += 1
            continue
        for slot_interval in slot_intervals:
            minutes = overlap_minutes(interval, slot_interval)
            if minutes > best[0]:
                best = (minutes, describe(interval, slot_zone), describe(slot_interval, slot_zone))
    return best[0], best[1], best[2], unusable


def converted_windows(windows, applicant_zone, slot_zone, as_of):
    """The applicant's windows written in the area's time zone, e.g. 'Mon 01:30-04:30'."""
    monday = week_start(as_of)
    texts = []
    for window in windows:
        if isinstance(window, dict):
            interval = to_interval(window.get("day"), window.get("from"), window.get("to"), applicant_zone, monday)
            if interval:
                texts.append(describe(interval, slot_zone))
    return texts


def as_slot(raw):
    """Area slots may be ['Tue','18:00','21:00'] or {'day':..,'from':..,'to':..}."""
    if isinstance(raw, (list, tuple)) and len(raw) == 3:
        return tuple(raw)
    if isinstance(raw, dict):
        return raw.get("day"), raw.get("from"), raw.get("to")
    return None


def parse_date(text):
    """'2026-12-01' -> date, or None."""
    try:
        return date.fromisoformat(text.strip()) if isinstance(text, str) else None
    except ValueError:
        return None
