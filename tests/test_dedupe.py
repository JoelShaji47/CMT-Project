from brasswork.dedupe import dedupe


def item(line, app_id, name, when, dob="1990-01-01", email="", phone=""):
    return {
        "line": line,
        "app": {
            "application_id": app_id,
            "submitted_at": when,
            "applicant": {"name": name, "date_of_birth": dob, "email": email, "phone": phone},
        },
    }


def ids(current):
    return [c["app"]["application_id"] for c in current]


def test_same_person_latest_wins_even_if_earlier_in_file():
    current, sup = dedupe([
        item(1, "A2", "Zoya Menon", "2026-11-20T18:00:00+05:30", email="ZOYA.MENON66​@EXAMPLE.COM"),
        item(2, "A1", "zoya  menon", "2026-11-05T10:00:00+05:30", email="zoya.menon66@example.com"),
    ])
    assert ids(current) == ["A2"]
    assert [(s["application_id"], s["replaced_by"]) for s in sup] == [("A1", "A2")]


def test_siblings_sharing_email_are_not_merged():
    current, sup = dedupe([
        item(1, "K1", "Kiran Kulkarni", "2026-11-13T14:31:00+05:30", dob="2011-03-23", email="kulkarni.family@example.net"),
        item(2, "K2", "Divya Kulkarni", "2026-11-21T01:12:00+05:30", dob="2013-09-29", email="kulkarni.family@example.net"),
    ])
    assert ids(current) == ["K1", "K2"] and sup == []


def test_three_submissions_all_point_to_the_latest():
    current, sup = dedupe([
        item(1, "P1", "Ravi", "2026-11-01T10:00:00+05:30"),
        item(2, "P3", "Ravi", "2026-11-03T10:00:00+05:30"),
        item(3, "P2", "Ravi", "2026-11-02T10:00:00+05:30"),
    ])
    assert ids(current) == ["P3"]
    assert {s["application_id"]: s["replaced_by"] for s in sup} == {"P1": "P3", "P2": "P3"}


def test_offsets_are_compared_as_real_moments():
    # 10:00 in London is 15:30 in India: later than 14:00 India time.
    current, _ = dedupe([
        item(1, "LON", "Sam", "2026-11-10T10:00:00+00:00"),
        item(2, "IND", "Sam", "2026-11-10T14:00:00+05:30"),
    ])
    assert ids(current) == ["LON"]


def test_missing_dob_falls_back_to_phone_and_bad_time_is_oldest():
    current, sup = dedupe([
        item(1, "X1", "Mira", "garbage", dob="", phone="+91 70000 11111"),
        item(2, "X2", "Mira", "2026-11-01T10:00:00+05:30", dob="", phone="07000011111"),
    ])
    assert ids(current) == ["X2"] and sup[0]["replaced_by"] == "X2"


def test_same_name_different_dob_are_different_people():
    current, _ = dedupe([
        item(1, "D1", "Akash Pillai", "2026-11-01T10:00:00+05:30", dob="1972-04-02"),
        item(2, "D2", "Akash Pillai", "2026-11-02T10:00:00+05:30", dob="1999-01-01"),
    ])
    assert ids(current) == ["D1", "D2"]
