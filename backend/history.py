"""Local history is kept apart from the replaceable data warehouse."""

import json
import sqlite3
from contextlib import closing, contextmanager
from uuid import uuid4

from .investigate import now


@contextmanager
def history(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as db, db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS reports(id TEXT PRIMARY KEY, payload TEXT);
            CREATE TABLE IF NOT EXISTS events(id TEXT, payload TEXT);
            CREATE TABLE IF NOT EXISTS tests(payload TEXT);
        """)
        yield db


def remember(path, report):
    uid = uuid4().hex
    record = dict(
        id=uid,
        created_at=now(),
        **{k: report[k] for k in ("summary", "recommendations", "verified_findings")},
    )
    with history(path) as db:
        db.execute("INSERT INTO reports VALUES(?,?)", (uid, json.dumps(record)))
    return uid


def records(path, limit):
    with history(path) as db:
        result = []
        for uid, text in db.execute(
            "SELECT * FROM reports ORDER BY rowid DESC LIMIT ?", (limit,)
        ):
            events = [
                json.loads(x)
                for (x,) in db.execute(
                    "SELECT payload FROM events WHERE id=? ORDER BY rowid", (uid,)
                )
            ]
            result.append(dict(**json.loads(text), decisions=events))
        return result


def decide(path, uid, data):
    event = {
        "decision": data["decision"],
        "note": data.get("note", ""),
        "recorded_at": now(),
        "action_executed": False,
    }
    with history(path) as db:
        if not db.execute("SELECT 1 FROM reports WHERE id=?", (uid,)).fetchone():
            return False
        db.execute("INSERT INTO events VALUES(?,?)", (uid, json.dumps(event)))
        return True


def save_run(path, run):
    with history(path) as db:
        db.execute("INSERT INTO tests VALUES(?)", (json.dumps(run),))


def saved_runs(path, model="", search=""):
    with history(path) as db:
        data = [
            json.loads(x)
            for (x,) in db.execute("SELECT payload FROM tests ORDER BY rowid DESC")
        ]
    return [
        x
        for x in data
        if (not model or model == x["model"])
        and search.casefold() in json.dumps(x).casefold()
    ]
