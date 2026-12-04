"""Find people who applied more than once and keep only their latest submission.

Who counts as "the same person"?
  - Same name AND same date of birth (both cleaned up first).
  - If the date of birth is missing: same name AND same email, or same name AND same phone.

Why not just email? Siblings can share a family email (e.g. kulkarni.family@example.net
is used by two different children). Matching on email alone would merge two people.

Every earlier submission points DIRECTLY to the person's latest one, even with three or
more submissions (APP-1 -> APP-3 and APP-2 -> APP-3, never APP-1 -> APP-2 -> APP-3),
because only the latest one appears in drafts and in the review app.
"""
from datetime import datetime, timezone

from .normalize import clean_text, key_text, norm_email, phone_digits

# Submissions whose time cannot be read are treated as the oldest possible.
_OLDEST = datetime.min.replace(tzinfo=timezone.utc)


def submitted_time(app):
    """Parse submitted_at (ISO 8601 with offset). Unreadable -> oldest possible time."""
    text = clean_text(app.get("submitted_at"))
    try:
        when = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return _OLDEST
    if when.tzinfo is None:  # no offset given: we cannot compare it safely, assume UTC
        when = when.replace(tzinfo=timezone.utc)
    return when


def identity_keys(app):
    """The keys that identify a person. Two submissions sharing any key are the same person."""
    applicant = app.get("applicant") or {}
    name = key_text(applicant.get("name"))
    dob = clean_text(applicant.get("date_of_birth"))
    if dob:
        return [("name+dob", name, dob)]
    keys = []
    email = norm_email(applicant.get("email"))
    phone = phone_digits(applicant.get("phone"))
    if email:
        keys.append(("name+email", name, email))
    if phone:
        keys.append(("name+phone", name, phone))
    return keys


def dedupe(usable):
    """Split loader output into (current, superseded_rows).

    current:         the latest submission of each person, in original file order
    superseded_rows: [{"application_id", "replaced_by"}] for every earlier submission
    """
    # 1. Group submissions into people. A small "union-find": person_of[i] points
    #    to the group leader, so submissions linked by any shared key end up together.
    person_of = list(range(len(usable)))

    def leader(i):
        while person_of[i] != i:
            i = person_of[i]
        return i

    first_with_key = {}
    for i, item in enumerate(usable):
        for key in identity_keys(item["app"]):
            if key in first_with_key:
                person_of[leader(i)] = leader(first_with_key[key])
            else:
                first_with_key[key] = i

    groups = {}
    for i in range(len(usable)):
        groups.setdefault(leader(i), []).append(i)

    # 2. In each group the winner is the latest submitted_at; a tie goes to the later line.
    winners, superseded = set(), []
    for members in groups.values():
        winner = max(members, key=lambda i: (submitted_time(usable[i]["app"]), usable[i]["line"]))
        winners.add(winner)
        winner_id = clean_text(usable[winner]["app"].get("application_id"))
        for i in members:
            if i != winner:
                loser_id = clean_text(usable[i]["app"].get("application_id"))
                superseded.append({"application_id": loser_id, "replaced_by": winner_id, "_line": usable[i]["line"]})

    current = [usable[i] for i in sorted(winners)]
    superseded.sort(key=lambda row: row["_line"])
    return current, superseded
