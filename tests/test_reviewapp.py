"""Review app backend, tested with FastAPI's TestClient: it sends the same requests the page
would, without starting a real server. Each test gets its own temporary decisions database."""
import csv
import io
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from brasswork.cli import main as run_pipeline
from reviewapp.data import find_input_dir
from reviewapp.server import create_app

DATA = Path(__file__).resolve().parent.parent / "data"


@pytest.fixture(scope="module")
def output_dir(tmp_path_factory):
    """One offline pipeline run on the real data, shared by the tests in this file."""
    out = tmp_path_factory.mktemp("run") / "out"
    assert run_pipeline(["--input", str(DATA), "--output", str(out), "--offline"]) == 0
    return out


@pytest.fixture
def client(output_dir, tmp_path):
    app = create_app(output_dir, DATA, db_path=tmp_path / "decisions.db")
    return TestClient(app)


def decide(client, application_id, decision, reason="", reviewer="Asha", note=""):
    return client.post(f"/api/applications/{application_id}/decisions",
                       json={"decision": decision, "reason": reason, "reviewer": reviewer, "note": note})


def test_list_shows_every_current_application_with_names(client):
    rows = client.get("/api/applications").json()
    assert len(rows) == 205
    assert all(row["name"] for row in rows)  # originals were found and joined by id
    zoya = [r for r in rows if r["application_id"] == "APP-24485"]
    assert zoya and zoya[0]["status"] in ("blocked", "unclear", "needs_induction", "ready")


def test_filters(client):
    everyone = client.get("/api/applications").json()
    review = client.get("/api/applications", params={"review": "yes"}).json()
    assert review and all(r["needs_review"] for r in review)
    assert len(review) + len(client.get("/api/applications", params={"review": "no"}).json()) == len(everyone)
    booking = client.get("/api/applications", params={"status": "needs_induction"}).json()
    assert booking and all(r["status"] == "needs_induction" for r in booking)
    metal = client.get("/api/applications", params={"area": "metal"}).json()  # any case
    assert metal and all("METAL" in r["requested_areas"] for r in metal)
    paper = client.get("/api/applications", params={"channel": "paper"}).json()
    assert paper and all(r["channel"] == "paper" for r in paper)
    found = client.get("/api/applications", params={"q": "app-24485"}).json()
    assert [r["application_id"] for r in found] == ["APP-24485"]


def test_detail_has_application_rules_and_draft(client):
    detail = client.get("/api/applications/APP-24485").json()
    assert detail["application"]["application_id"] == "APP-24485"
    assert detail["rule_checks"] and detail["draft"]["application_id"] == "APP-24485"
    assert detail["replaced"] == ["APP-76366"]  # Zoya's earlier submission
    assert detail["decisions"] == [] and detail["current_decision"] is None
    assert client.get("/api/applications/APP-NOPE").status_code == 404


def test_changing_a_decision_keeps_the_history(client):
    assert decide(client, "APP-24485", "ask_for_info", note="Which date suits you?").status_code == 201
    history = decide(client, "APP-24485", "book_induction").json()
    assert [h["decision"] for h in history] == ["ask_for_info", "book_induction"]
    detail = client.get("/api/applications/APP-24485").json()
    assert detail["current_decision"]["decision"] == "book_induction"
    booked = client.get("/api/applications", params={"decision": "book_induction"}).json()
    assert [r["application_id"] for r in booked] == ["APP-24485"]
    assert len(client.get("/api/applications", params={"decision": "none"}).json()) == 204


def test_bad_decisions_are_refused(client):
    assert decide(client, "APP-24485", "decline", reason="  ").status_code == 422  # needs a reason
    assert decide(client, "APP-24485", "approve").status_code == 422  # not one of the three
    assert decide(client, "APP-24485", "book_induction", reviewer="").status_code == 422
    assert decide(client, "APP-24485", "ask_for_info", note="x" * 3000).status_code == 422
    assert decide(client, "APP-76366", "book_induction").status_code == 404  # superseded: not current
    assert client.get("/api/applications/APP-24485").json()["decisions"] == []  # nothing was stored
    assert decide(client, "APP-24485", "decline", reason="Under the minimum age").status_code == 201


def test_decision_never_changes_the_draft(client, output_dir):
    before = (output_dir / "drafts.jsonl").read_bytes()
    draft_before = client.get("/api/applications/APP-24485").json()["draft"]
    decide(client, "APP-24485", "decline", reason="Area closed")
    assert client.get("/api/applications/APP-24485").json()["draft"] == draft_before
    assert (output_dir / "drafts.jsonl").read_bytes() == before


def test_history_cannot_be_edited_or_deleted(tmp_path, output_dir):
    db = tmp_path / "decisions.db"
    client = TestClient(create_app(output_dir, DATA, db_path=db))
    decide(client, "APP-24485", "book_induction")
    connection = sqlite3.connect(db)
    for sql in ("UPDATE decisions SET decision = 'decline'", "DELETE FROM decisions"):
        with pytest.raises(sqlite3.DatabaseError, match="append-only"):
            connection.execute(sql)
    connection.close()


def test_export_has_every_decision_and_marks_the_current_one(client):
    decide(client, "APP-24485", "ask_for_info")
    decide(client, "APP-24485", "decline", reason="Needs a guardian, none given")
    response = client.get("/api/decisions.csv")
    assert response.status_code == 200 and "decisions.csv" in response.headers["content-disposition"]
    rows = list(csv.DictReader(io.StringIO(response.text)))
    assert list(rows[0]) == ["decision_id", "application_id", "decision", "reason", "note", "reviewer",
                             "decided_at", "is_current"]
    assert [(r["decision"], r["is_current"]) for r in rows] == [("ask_for_info", "no"), ("decline", "yes")]
    assert rows[1]["reason"] == "Needs a guardian, none given"


def test_rejected_and_superseded_are_visible(client):
    excluded = client.get("/api/excluded").json()
    assert {"line_number", "application_id", "reason"} <= set(excluded["rejected"][0])
    assert {"application_id": "APP-76366", "replaced_by": "APP-24485"} in excluded["superseded"]
    counts = client.get("/api/summary").json()["counts"]
    assert counts["applications"] == 205 and counts["rejected"] == len(excluded["rejected"])


def test_input_folder_found_from_run_info_and_app_works_without_it(output_dir, tmp_path, monkeypatch):
    found = find_input_dir(output_dir)
    assert found is not None and Path(found).resolve() == DATA.resolve()  # via run_info's relative path
    monkeypatch.chdir(tmp_path)  # no ./data here either
    copy = tmp_path / "copied_out"
    copy.mkdir()
    for name in ("drafts.jsonl", "rule_checks.csv", "rejected.csv", "superseded.csv"):
        (copy / name).write_bytes((output_dir / name).read_bytes())
    assert find_input_dir(copy) is None
    client = TestClient(create_app(copy, None, db_path=tmp_path / "d.db"))
    rows = client.get("/api/applications").json()
    assert len(rows) == 205 and rows[0]["name"] == ""  # still usable, just without originals
    assert client.get("/api/applications/APP-24485").json()["application"] is None


def test_built_page_is_served_without_node(client):
    """web/dist is committed, so the page works with only Python installed."""
    page = client.get("/")
    assert page.status_code == 200 and '<div id="root">' in page.text


def check(area, name, result):
    return {"area_id": area, "check": name, "result": result}


def test_status_summary_of_rule_checks():
    from reviewapp.data import application_status
    ready = [check("WOOD", "area_open", "pass"), check("WOOD", "induction", "pass")]
    no_induction = [check("WOOD", "area_open", "pass"), check("WOOD", "induction", "fail")]
    too_young = [check("METAL", "area_open", "pass"), check("METAL", "age", "fail")]
    unclear = [check("PRINT", "age", "unclear"), check("PRINT", "induction", "fail")]
    assert application_status(ready)[0] == "ready"
    assert application_status(no_induction)[0] == "needs_induction"  # induction fail = needs booking
    assert application_status(too_young)[0] == "blocked"
    assert application_status(unclear)[0] == "unclear"               # unclear comes before booking
    # One blocked area does not block the whole application.
    assert application_status(too_young + no_induction) == ("needs_induction",
                                                            {"METAL": "blocked", "WOOD": "needs_induction"})
    assert application_status([])[0] == "none"


def test_unknown_area_does_not_block_the_usable_one(client):
    # APP-33641 asks for ELEC (fine, needs an induction) and ROBOTICS (no such area).
    detail = client.get("/api/applications/APP-33641").json()
    assert detail["area_status"]["ROBOTICS"] == "blocked"
    assert detail["status"] == "needs_induction"
    summary = client.get("/api/summary").json()
    assert sum(summary["status_counts"].values()) == 205
