"""Local, single-workspace log. Decisions record intent only."""
from contextlib import closing, contextmanager
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
from typing import Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, Field

from src.config import PROJECT_ROOT, get_settings
from .decisions import Request
from .investigation import Investigation


STORE = PROJECT_ROOT / "data" / "decisions.sqlite3"


class Decision(Request):
    decision: Literal["approve", "decline", "defer"]
    note: str = Field("", max_length=500)


class Event(Decision):
    recorded_at: datetime
    action_executed: Literal[False] = False


class Record(BaseModel):
    id: UUID
    created_at: datetime
    summary: str
    recommendations: list[str]
    verified_findings: list[str]
    decisions: list[Event]


class StorageError(RuntimeError):
    pass


def check_store(path: Path):
    # Never accept a path from the API or follow redirected files into the source database.
    root = PROJECT_ROOT.resolve()
    source = get_settings().db_path.resolve()
    for suffix in ("", "-journal", "-wal", "-shm"):
        file = path.with_name(path.name + suffix)
        if (not file.resolve().is_relative_to(root) or file.resolve() == source
                or file.is_symlink() or (file.exists() and file.stat().st_nlink > 1)):
            raise StorageError("Unsafe decision store")


@contextmanager
def store():
    try:
        check_store(STORE)
        STORE.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(STORE, timeout=3)) as db, db:
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("""CREATE TABLE IF NOT EXISTS investigations (
                id TEXT PRIMARY KEY, created TEXT NOT NULL, summary TEXT NOT NULL,
                recommendations TEXT NOT NULL, findings TEXT NOT NULL)""")
            db.execute("""CREATE TABLE IF NOT EXISTS decisions (
                investigation TEXT REFERENCES investigations(id), recorded TEXT NOT NULL,
                decision TEXT NOT NULL, note TEXT NOT NULL)""")
            db.execute("CREATE INDEX IF NOT EXISTS decisions_by_id ON decisions(investigation)")
            yield db
    except (OSError, sqlite3.Error, ValueError) as exc:
        raise StorageError("Decision storage unavailable") from exc


def remember(report: Investigation) -> str:
    key = str(uuid4())
    with store() as db:
        db.execute("INSERT INTO investigations VALUES (?,?,?,?,?)",
                   (key, datetime.now(timezone.utc).isoformat(), report.summary,
                    json.dumps(report.recommendations), json.dumps(report.verified_findings)))
    return key


def record(key: UUID, decision: Decision) -> Event | None:
    event = Event(**decision.model_dump(), recorded_at=datetime.now(timezone.utc))
    with store() as db:
        cursor = db.execute("""INSERT INTO decisions
            SELECT id, ?, ?, ? FROM investigations WHERE id = ?""",
            (event.recorded_at.isoformat(), event.decision, event.note, str(key)))
        return event if cursor.rowcount else None


def recent(limit: int) -> list[Record]:
    with store() as db:
        rows = db.execute("SELECT * FROM investigations ORDER BY rowid DESC LIMIT ?", (limit,))
        results = []
        for key, created, summary, recommendations, findings in rows:
            events = db.execute("""SELECT recorded, decision, note FROM decisions
                WHERE investigation=? ORDER BY rowid DESC LIMIT 50""", (key,))
            results.append(Record(
                id=key, created_at=created, summary=summary, recommendations=json.loads(recommendations),
                verified_findings=json.loads(findings),
                decisions=[Event(recorded_at=t, decision=d, note=n) for t, d, n in events]))
        return results
