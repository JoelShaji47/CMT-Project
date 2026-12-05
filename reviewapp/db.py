"""Staff decisions, stored in a small SQLite database file (sqlite3 is built into Python).

Append-only: a decision is never edited or deleted. Changing your mind ADDS a new row,
so the full history is kept and the current decision is simply the newest row.
Two database triggers refuse UPDATE and DELETE, so even a coding mistake can't rewrite history.

Decisions live here, apart from drafts.jsonl: the model's draft is never changed by a decision.
"""
import sqlite3
from datetime import datetime, timezone

# The three decisions the task allows. Key (stored, exported) -> label (shown on buttons).
DECISIONS = {
    "book_induction": "Book an induction",
    "ask_for_info": "Ask for more information",
    "decline": "Decline",
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS decisions (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    application_id TEXT NOT NULL,
    decision       TEXT NOT NULL,
    reason         TEXT NOT NULL DEFAULT '',
    note           TEXT NOT NULL DEFAULT '',
    reviewer       TEXT NOT NULL,
    decided_at     TEXT NOT NULL
);
CREATE TRIGGER IF NOT EXISTS decisions_no_update BEFORE UPDATE ON decisions
BEGIN SELECT RAISE(ABORT, 'decisions are append-only'); END;
CREATE TRIGGER IF NOT EXISTS decisions_no_delete BEFORE DELETE ON decisions
BEGIN SELECT RAISE(ABORT, 'decisions are append-only'); END;
"""

COLUMNS = ["id", "application_id", "decision", "reason", "note", "reviewer", "decided_at"]


class DecisionStore:
    def __init__(self, path):
        self.path = str(path)
        connection = sqlite3.connect(self.path)
        try:
            connection.executescript(SCHEMA)
        finally:
            connection.close()

    def _query(self, sql, params=()):
        """Run one statement on a fresh connection and return the rows as dicts.
        A fresh connection per call keeps it safe when the web server uses several threads."""
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        try:
            with connection:  # commits on success, rolls back on error
                return [dict(row) for row in connection.execute(sql, params)]
        finally:
            connection.close()

    def add(self, application_id, decision, reason, note, reviewer):
        """Record a decision; returns the stored row."""
        decided_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        connection = sqlite3.connect(self.path)
        try:
            with connection:
                cursor = connection.execute(
                    "INSERT INTO decisions (application_id, decision, reason, note, reviewer, decided_at) "
                    "VALUES (?, ?, ?, ?, ?, ?)", (application_id, decision, reason, note, reviewer, decided_at))
                new_id = cursor.lastrowid  # the id SQLite gave the new row
        finally:
            connection.close()
        return self._query(f"SELECT {', '.join(COLUMNS)} FROM decisions WHERE id = ?", (new_id,))[0]

    def history(self, application_id):
        """Every decision for one application, oldest first."""
        return self._query(f"SELECT {', '.join(COLUMNS)} FROM decisions WHERE application_id = ? ORDER BY id",
                           (application_id,))

    def all(self):
        """Every decision for every application, oldest first."""
        return self._query(f"SELECT {', '.join(COLUMNS)} FROM decisions ORDER BY id")

    def current(self):
        """{application_id: newest decision row}."""
        latest = {}
        for row in self.all():
            latest[row["application_id"]] = row  # later rows overwrite earlier ones
        return latest
