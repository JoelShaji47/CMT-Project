import json

from brasswork.loader import load_applications
from brasswork.normalize import clean_text, norm_email, phone_digits


def good(app_id="APP-1", **changes):
    app = {
        "application_id": app_id,
        "applicant": {"name": "Asha Rao", "email": "asha@example.com", "phone": ""},
        "requested_areas": ["ELEC"],
    }
    app.update(changes)
    return json.dumps(app)


def write(tmp_path, lines, ending="\n", bom=False):
    path = tmp_path / "applications.jsonl"
    text = ending.join(lines) + ending
    path.write_bytes(("﻿" if bom else "").encode() + text.encode("utf-8"))
    return path


def test_valid_and_invalid_lines(tmp_path):
    lines = [
        good("APP-1"),
        '{"application_id": "APP-2", broken',
        good("APP-3", applicant={"name": "B", "email": "", "phone": ""}),
        good("APP-4", requested_areas=[]),
        good("APP-1"),  # duplicate id
        "[1, 2, 3]",  # valid JSON but not an object
        "",  # blank line: skipped, not rejected
        good("APP-5", applicant={"name": "  ", "email": "x@y.z"}),
        good("APP-6", requested_areas=None),
    ]
    usable, rejected = load_applications(write(tmp_path, lines))
    assert [u["app"]["application_id"] for u in usable] == ["APP-1"]
    by_line = {r["line_number"]: r for r in rejected}
    assert set(by_line) == {2, 3, 4, 5, 6, 8, 9}
    assert by_line[2]["application_id"] == "APP-2"  # id recovered from broken JSON
    assert "JSON" in by_line[2]["reason"]
    assert "contact" in by_line[3]["reason"]
    assert "no requested areas" in by_line[4]["reason"]
    assert "duplicate" in by_line[5]["reason"] and "line 1" in by_line[5]["reason"]
    assert by_line[6]["application_id"] == ""
    assert "name" in by_line[8]["reason"]


def test_bom_and_windows_line_endings(tmp_path):
    usable, rejected = load_applications(write(tmp_path, [good("A"), good("B")], "\r\n", bom=True))
    assert len(usable) == 2 and rejected == []


def test_phone_only_is_enough(tmp_path):
    line = good("APP-9", applicant={"name": "C", "email": "", "phone": "070001"})
    usable, rejected = load_applications(write(tmp_path, [line]))
    assert len(usable) == 1 and not rejected


def test_normalisation():
    assert norm_email("ZOYA.MENON66​@EXAMPLE.COM") == "zoya.menon66@example.com"
    assert clean_text("  Zoya   Menon ") == "Zoya Menon"
    assert clean_text(None) == "" and clean_text(42) == ""
    assert phone_digits("+91 70008 78237") == phone_digits("70008-78237") == "7000878237"
