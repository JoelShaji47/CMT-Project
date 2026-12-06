"""The review app's web server (FastAPI): a small JSON API plus the built React page.

API (all under /api):
  GET  /api/summary                          counts, model, areas: for the header and filters
  GET  /api/applications?q=&area=&status=&review=&decision=&channel=
                                             the filtered list
  GET  /api/applications/{id}                one application: original, rule checks, draft, history
  POST /api/applications/{id}/decisions      record a staff decision (checked here, not only in the page)
  GET  /api/excluded                         rejected and superseded lines, so nothing disappears silently
  GET  /api/decisions.csv                    download every decision

Nothing here edits the pipeline's files or the draft. The only thing written is a new decision row.
"""
import csv
import io
from pathlib import Path

from fastapi import FastAPI, HTTPException, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .data import STATUSES, application_status, load_run
from .db import DECISIONS, DecisionStore

WEB_DIST = Path(__file__).resolve().parent.parent / "web" / "dist"  # built React page (committed)

EXPORT_COLUMNS = ["decision_id", "application_id", "decision", "reason", "note", "reviewer",
                  "decided_at", "is_current"]
MAX_TEXT = 2000  # characters allowed in reason / note
MAX_NAME = 100   # characters allowed in reviewer


class DecisionIn(BaseModel):
    """What the page sends when a staff member records a decision."""
    decision: str
    reason: str = ""
    note: str = ""
    reviewer: str = ""


def check_decision(body):
    """Clean and check a decision; raises HTTP 422 with a plain message if it is not allowed."""
    decision = body.decision.strip()
    reason, note, reviewer = body.reason.strip(), body.note.strip(), body.reviewer.strip()
    if decision not in DECISIONS:
        raise HTTPException(422, f"decision must be one of: {', '.join(DECISIONS)}")
    if decision == "decline" and not reason:
        raise HTTPException(422, "a decline needs a reason")
    if not reviewer:
        raise HTTPException(422, "please give the reviewer's name")
    if len(reason) > MAX_TEXT or len(note) > MAX_TEXT or len(reviewer) > MAX_NAME:
        raise HTTPException(422, "text is too long")
    return decision, reason, note, reviewer


def create_app(output_dir, input_dir=None, db_path=None):
    output_dir = Path(output_dir)
    run = load_run(output_dir, input_dir)
    store = DecisionStore(db_path or output_dir / "decisions.db")
    drafts_by_id = {d["application_id"]: d for d in run["drafts"]}
    app = FastAPI(title="Brasswork application review")

    def requested_areas(application_id):
        """Area ids asked for: from the original application, else from the rule checks."""
        original = run["apps"].get(application_id) or {}
        areas = [str(a).strip().upper() for a in (original.get("requested_areas") or []) if str(a).strip()]
        if not areas:
            areas = list(dict.fromkeys(c["area_id"] for c in run["checks"].get(application_id, [])))
        return areas

    def list_row(draft, current):
        """The short version of an application shown in the list."""
        application_id = draft["application_id"]
        original = run["apps"].get(application_id) or {}
        applicant = original.get("applicant") if isinstance(original.get("applicant"), dict) else {}
        checks = run["checks"].get(application_id, [])
        decision = current.get(application_id)
        status, by_area = application_status(checks)
        return {
            "application_id": application_id,
            "name": str(applicant.get("name") or ""),
            "channel": str(original.get("channel") or ""),
            "submitted_at": str(original.get("submitted_at") or ""),
            "requested_areas": requested_areas(application_id),
            "status": status,
            "area_status": by_area,
            "needs_review": bool(draft.get("needs_review")),
            "tags": draft.get("tags", []),
            "drafted_by": draft.get("drafted_by", ""),
            "decision": decision["decision"] if decision else "",
            "decided_at": decision["decided_at"] if decision else "",
        }

    @app.get("/api/summary")
    def summary():
        current = store.current()
        return {
            "run_info": run["run_info"],
            "input_dir": run["input_dir"],
            "originals_found": bool(run["apps"]),
            "areas": run["areas"],
            "decisions": DECISIONS,
            "statuses": STATUSES,
            "status_counts": {key: sum(application_status(run["checks"].get(d["application_id"], []))[0] == key
                                       for d in run["drafts"]) for key in STATUSES},
            "counts": {
                "applications": len(run["drafts"]),
                "decided": sum(d["application_id"] in current for d in run["drafts"]),
                "needs_review": sum(bool(d.get("needs_review")) for d in run["drafts"]),
                "rejected": len(run["rejected"]),
                "superseded": len(run["superseded"]),
            },
        }

    @app.get("/api/applications")
    def list_applications(q: str = "", area: str = "", status: str = "", review: str = "",
                          decision: str = "", channel: str = ""):
        """Filters (all optional, combined with AND):
        q        text found in the id, name, tags or summary (any case)
        area     requested area id, e.g. METAL
        status   blocked | unclear | needs_induction | ready   (summary of the rule checks)
        review   yes | no               (does the draft say a person should read the original?)
        decision none | book_induction | ask_for_info | decline   (current decision)
        channel  web | paper
        """
        current = store.current()
        rows = []
        for draft in run["drafts"]:
            row = list_row(draft, current)
            text = " ".join([row["application_id"], row["name"], " ".join(row["tags"]),
                             str(draft.get("summary", ""))]).lower()
            if q and q.strip().lower() not in text:
                continue
            if area and area.strip().upper() not in row["requested_areas"]:
                continue
            if status and row["status"] != status:
                continue
            if review and row["needs_review"] != (review == "yes"):
                continue
            if decision and row["decision"] != ("" if decision == "none" else decision):
                continue
            if channel and row["channel"] != channel:
                continue
            rows.append(row)
        return rows

    @app.get("/api/applications/{application_id}")
    def application_detail(application_id: str):
        draft = drafts_by_id.get(application_id)
        if draft is None:
            raise HTTPException(404, "no current application with that id")
        history = store.history(application_id)
        return {
            "application_id": application_id,
            "application": run["apps"].get(application_id),  # None if the input folder is missing
            "rule_checks": run["checks"].get(application_id, []),
            "status": application_status(run["checks"].get(application_id, []))[0],
            "area_status": application_status(run["checks"].get(application_id, []))[1],
            "draft": draft,
            "decisions": history,
            "current_decision": history[-1] if history else None,
            "replaced": run["replaced"].get(application_id, []),
            "areas": run["areas"],
        }

    @app.post("/api/applications/{application_id}/decisions", status_code=201)
    def add_decision(application_id: str, body: DecisionIn):
        if application_id not in drafts_by_id:
            raise HTTPException(404, "no current application with that id")
        decision, reason, note, reviewer = check_decision(body)
        store.add(application_id, decision, reason, note, reviewer)
        return store.history(application_id)

    @app.get("/api/excluded")
    def excluded():
        return {"rejected": run["rejected"], "superseded": run["superseded"]}

    @app.get("/api/decisions.csv")
    def export_decisions():
        """Every decision ever recorded (the full history), oldest first.
        is_current is "yes" on the newest decision for each application."""
        rows = store.all()
        current_ids = {row["id"] for row in store.current().values()}
        buffer = io.StringIO()
        writer = csv.DictWriter(buffer, fieldnames=EXPORT_COLUMNS, lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({"decision_id": row["id"], "application_id": row["application_id"],
                             "decision": row["decision"], "reason": row["reason"], "note": row["note"],
                             "reviewer": row["reviewer"], "decided_at": row["decided_at"],
                             "is_current": "yes" if row["id"] in current_ids else "no"})
        return Response(buffer.getvalue(), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": 'attachment; filename="decisions.csv"'})

    # The page itself. Mounted LAST so the /api routes above are matched first.
    if (WEB_DIST / "index.html").is_file():
        app.mount("/", StaticFiles(directory=WEB_DIST, html=True), name="web")
    else:
        @app.get("/")
        def no_page():
            return Response("The web page has not been built (web/dist is missing). "
                            "The API is running at /api/applications.", media_type="text/plain")

    return app
