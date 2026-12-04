from datetime import date

from brasswork.rules import check_application, load_areas

AS_OF = date(2026, 12, 1)
AREAS = {
    "ELEC": {"area_id": "ELEC", "name": "Electronics", "min_age": 12, "guardian_below": 16, "induction": "IND-ELEC",
             "open_slots": [["Mon", "17:00", "20:00"], ["Sun", "11:00", "15:00"]], "status": "open"},
    "WOOD": {"area_id": "WOOD", "name": "Woodshop", "min_age": 16, "guardian_below": 18, "induction": "IND-WOOD",
             "open_slots": [["Sat", "10:00", "16:00"]], "status": "open"},
    "TEXT": {"area_id": "TEXT", "name": "Textiles", "min_age": 12, "guardian_below": 16, "induction": "IND-TEXT",
             "open_slots": [["Wed", "18:00", "21:00"]], "status": "open"},
    "LASER": {"area_id": "LASER", "name": "Laser", "min_age": 16, "guardian_below": 18, "induction": "IND-LASER",
              "open_slots": [], "status": "closed", "closed_until": "2027-02-15"},
}


def app(areas=("ELEC",), dob="1990-01-01", stated=None, guardian=None, inductions=(),
        tz="Asia/Kolkata", windows=(("Mon", "17:00", "19:00"),), notes=""):
    applicant = {"name": "T", "date_of_birth": dob}
    if stated is not None:
        applicant["stated_age"] = stated
    return {
        "application_id": "APP-1", "submitted_at": "2026-11-20T10:00:00+05:30",
        "applicant": applicant, "guardian": guardian, "requested_areas": list(areas),
        "inductions": [{"induction": i, "completed_on": d} for i, d in inductions],
        "availability": {"timezone": tz, "windows": [{"day": d, "from": f, "to": t} for d, f, t in windows], "notes": notes},
    }


def results(application):
    rows = check_application(application, AREAS, AS_OF, "Asia/Kolkata")
    return {(r["area_id"], r["check"]): r["result"] for r in rows}


def test_closed_and_unknown_areas_get_only_area_open():
    res = results(app(areas=("LASER", "robotics", "ELEC", "ELEC")))
    assert res[("LASER", "area_open")] == "fail"
    assert res[("ROBOTICS", "area_open")] == "fail"
    assert ("LASER", "age") not in res and ("ROBOTICS", "age") not in res
    assert len([k for k in res if k[0] == "ELEC"]) == 4  # repeated ELEC checked once


def test_age_rules():
    assert results(app(areas=("WOOD",), dob="2012-06-01"))[("WOOD", "age")] == "fail"  # 14 < 16
    assert results(app(areas=("WOOD",), dob="2009-06-01"))[("WOOD", "age")] == "fail"  # 17, no guardian
    assert results(app(areas=("WOOD",), dob="2009-06-01", guardian={"name": "Mum"}))[("WOOD", "age")] == "pass"
    assert results(app(areas=("WOOD",), dob="2009-06-01", guardian={"name": ""}))[("WOOD", "age")] == "fail"
    assert results(app(dob="2011-04-07", stated=19))[("ELEC", "age")] == "unclear"  # DOB says 15
    assert results(app(dob="not a date", stated=30))[("ELEC", "age")] == "unclear"
    # birthday between submitting (20 Nov) and as_of (1 Dec): stated age 35 still accepted
    assert results(app(dob="1990-11-25", stated=35))[("ELEC", "age")] == "pass"


def test_induction_twelve_month_rule():
    assert results(app(inductions=[("IND-ELEC", "2025-11-28")]))[("ELEC", "induction")] == "fail"  # expired
    assert results(app(inductions=[("IND-ELEC", "2025-12-10")]))[("ELEC", "induction")] == "pass"
    assert results(app(inductions=[("IND-ELEC", "2025-12-01")]))[("ELEC", "induction")] == "fail"  # anniversary
    assert results(app(inductions=[("IND-WOOD", "2026-06-01")]))[("ELEC", "induction")] == "fail"  # wrong one
    assert results(app(inductions=[("IND-ELEC", "2027-01-01")]))[("ELEC", "induction")] == "unclear"  # future
    assert results(app())[("ELEC", "induction")] == "fail"  # none


def test_availability_time_zones():
    # London Sat 05:00-07:00 = IST 10:30-12:30 -> overlaps Woodshop Sat 10:00-16:00
    assert results(app(areas=("WOOD",), tz="Europe/London", windows=[("Sat", "05:00", "07:00")]))[("WOOD", "availability")] == "pass"
    # Singapore Wed 21:00-00:00 crosses midnight, = IST 18:30-21:30 -> 150 min with Textiles
    assert results(app(areas=("TEXT",), tz="Asia/Singapore", windows=[("Wed", "21:00", "00:00")]))[("TEXT", "availability")] == "pass"
    # London Sun 20:00-23:00 = IST Mon 01:30-04:30 -> no slot
    assert results(app(tz="Europe/London", windows=[("Sun", "20:00", "23:00")]))[("ELEC", "availability")] == "fail"
    # London Sun 23:00-13:00 = IST Mon 04:30-18:30: lands in NEXT week's Monday slot -> 90 min
    assert results(app(tz="Europe/London", windows=[("Sun", "23:00", "13:00")]))[("ELEC", "availability")] == "pass"


def test_availability_overlap_threshold_and_unclear():
    assert results(app(windows=[("Mon", "16:00", "18:00")]))[("ELEC", "availability")] == "pass"  # exactly 60
    assert results(app(windows=[("Mon", "16:00", "17:59")]))[("ELEC", "availability")] == "fail"  # 59
    assert results(app(tz=None))[("ELEC", "availability")] == "unclear"
    assert results(app(tz="Mars/Base"))[("ELEC", "availability")] == "unclear"
    assert results(app(tz=None, windows=[], notes="weekday evenings"))[("ELEC", "availability")] == "unclear"
    assert results(app(windows=[("Funday", "17:00", "19:00")]))[("ELEC", "availability")] == "unclear"


def test_weird_shapes_never_crash():
    odd = app()
    odd["inductions"] = "none"
    odd["availability"] = None
    res = results(odd)
    assert res[("ELEC", "induction")] == "unclear" and res[("ELEC", "availability")] == "unclear"


def test_load_areas_bad_file(tmp_path):
    bad = tmp_path / "areas.json"
    bad.write_text("{not json")
    areas, as_of, _, error = load_areas(bad)
    assert areas == {} and as_of == AS_OF and error
    rows = check_application(app(), areas, as_of, None, error)
    assert rows == [{"application_id": "APP-1", "area_id": "ELEC", "check": "area_open", "result": "unclear", "detail": error}]
