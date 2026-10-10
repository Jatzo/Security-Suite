# SPDX-License-Identifier: GPL-3.0-only
# Additional terms apply under GPLv3 section 7: see NOTICE.md.
"""SQLite persistence: schema, migrations, integrity checks, backups, export and import.

The progress database is the learner's record. Rules:
- it is never deleted or silently replaced;
- a backup is taken on every application start and before any import or restore;
- if the database fails its integrity check it is moved aside (never deleted) and the most
  recent good backup is restored.
"""
from __future__ import annotations

import json
import os
import shutil
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 1
EXPORT_FORMAT = "secplus-tutor-progress"
BACKUP_KEEP = 20

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB = ROOT / "progress" / "progress.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS plan_versions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    reason TEXT NOT NULL,
    plan_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS lesson_progress (
    lesson_id TEXT PRIMARY KEY,
    status TEXT NOT NULL CHECK (status IN ('not_started','in_progress','completed')),
    started_at TEXT,
    completed_at TEXT,
    sections_seen TEXT NOT NULL DEFAULT '[]',
    time_spent_sec INTEGER NOT NULL DEFAULT 0,
    check_session_id INTEGER,
    test_session_id INTEGER
);
CREATE TABLE IF NOT EXISTS sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('active','completed','abandoned')),
    created_at TEXT NOT NULL,
    completed_at TEXT,
    lesson_id TEXT,
    title TEXT NOT NULL DEFAULT '',
    config_json TEXT NOT NULL DEFAULT '{}',
    items_json TEXT NOT NULL DEFAULT '[]',
    position INTEGER NOT NULL DEFAULT 0,
    time_limit_sec INTEGER,
    deadline_at TEXT,
    score REAL,
    total INTEGER,
    result_json TEXT
);
CREATE TABLE IF NOT EXISTS attempts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id INTEGER NOT NULL REFERENCES sessions(id),
    session_kind TEXT NOT NULL,
    question_id TEXT NOT NULL,
    objective_id TEXT NOT NULL,
    topics_json TEXT NOT NULL,
    answered_at TEXT NOT NULL,
    answered_on TEXT NOT NULL,
    response_json TEXT NOT NULL,
    correct INTEGER NOT NULL,
    score REAL NOT NULL,
    confidence INTEGER,
    time_taken_sec INTEGER,
    difficulty INTEGER NOT NULL,
    qtype TEXT NOT NULL,
    style TEXT NOT NULL,
    timed INTEGER NOT NULL DEFAULT 0,
    chosen_concept TEXT,
    correct_concept TEXT,
    misconception TEXT,
    dont_know INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_attempts_question ON attempts(question_id);
CREATE INDEX IF NOT EXISTS idx_attempts_session ON attempts(session_id);
CREATE INDEX IF NOT EXISTS idx_attempts_objective ON attempts(objective_id);
CREATE TABLE IF NOT EXISTS attempt_topics (
    attempt_id INTEGER NOT NULL REFERENCES attempts(id),
    topic_id TEXT NOT NULL,
    PRIMARY KEY (attempt_id, topic_id)
);
CREATE INDEX IF NOT EXISTS idx_attempt_topics_topic ON attempt_topics(topic_id);
CREATE TABLE IF NOT EXISTS topic_state (
    topic_id TEXT PRIMARY KEY,
    level INTEGER NOT NULL DEFAULT 0,
    lesson_seen INTEGER NOT NULL DEFAULT 0,
    srs_interval REAL NOT NULL DEFAULT 0,
    srs_ease REAL NOT NULL DEFAULT 2.3,
    srs_reps INTEGER NOT NULL DEFAULT 0,
    srs_due TEXT,
    srs_last_update TEXT,
    lapses INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT
);
CREATE TABLE IF NOT EXISTS confusions (
    chosen_concept TEXT NOT NULL,
    correct_concept TEXT NOT NULL,
    count INTEGER NOT NULL DEFAULT 0,
    last_at TEXT NOT NULL,
    last_drill_at TEXT,
    PRIMARY KEY (chosen_concept, correct_concept)
);
CREATE TABLE IF NOT EXISTS notes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL CHECK (kind IN ('note','explanation')),
    lesson_id TEXT,
    topic_id TEXT,
    prompt TEXT,
    body TEXT NOT NULL,
    self_rating INTEGER,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS study_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    day TEXT NOT NULL,
    activity TEXT NOT NULL,
    ref TEXT,
    seconds INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_study_log_day ON study_log(day);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    at TEXT NOT NULL,
    kind TEXT NOT NULL,
    detail_json TEXT NOT NULL DEFAULT '{}'
);
"""

USER_TABLES = ["settings", "plan_versions", "lesson_progress", "sessions", "attempts", "attempt_topics",
               "topic_state", "confusions", "notes", "study_log", "events"]

# Static column lists and literal SQL per table, used by export/import. Keeping every statement
# literal means no SQL identifier is ever built from imported data.
TABLE_COLUMNS: dict[str, tuple[str, ...]] = {
    "settings": ("key", "value"),
    "plan_versions": ("id", "created_at", "reason", "plan_json"),
    "lesson_progress": ("lesson_id", "status", "started_at", "completed_at", "sections_seen", "time_spent_sec",
                        "check_session_id", "test_session_id"),
    "sessions": ("id", "kind", "status", "created_at", "completed_at", "lesson_id", "title", "config_json",
                 "items_json", "position", "time_limit_sec", "deadline_at", "score", "total", "result_json"),
    "attempts": ("id", "session_id", "session_kind", "question_id", "objective_id", "topics_json", "answered_at",
                 "answered_on", "response_json", "correct", "score", "confidence", "time_taken_sec", "difficulty",
                 "qtype", "style", "timed", "chosen_concept", "correct_concept", "misconception", "dont_know"),
    "attempt_topics": ("attempt_id", "topic_id"),
    "topic_state": ("topic_id", "level", "lesson_seen", "srs_interval", "srs_ease", "srs_reps", "srs_due",
                    "srs_last_update", "lapses", "updated_at"),
    "confusions": ("chosen_concept", "correct_concept", "count", "last_at", "last_drill_at"),
    "notes": ("id", "kind", "lesson_id", "topic_id", "prompt", "body", "self_rating", "created_at", "updated_at"),
    "study_log": ("id", "day", "activity", "ref", "seconds", "created_at"),
    "events": ("id", "at", "kind", "detail_json"),
}

SELECT_SQL: dict[str, str] = {
    "settings": "SELECT * FROM settings",
    "plan_versions": "SELECT * FROM plan_versions",
    "lesson_progress": "SELECT * FROM lesson_progress",
    "sessions": "SELECT * FROM sessions",
    "attempts": "SELECT * FROM attempts",
    "attempt_topics": "SELECT * FROM attempt_topics",
    "topic_state": "SELECT * FROM topic_state",
    "confusions": "SELECT * FROM confusions",
    "notes": "SELECT * FROM notes",
    "study_log": "SELECT * FROM study_log",
    "events": "SELECT * FROM events",
}

DELETE_SQL: dict[str, str] = {
    "settings": "DELETE FROM settings",
    "plan_versions": "DELETE FROM plan_versions",
    "lesson_progress": "DELETE FROM lesson_progress",
    "sessions": "DELETE FROM sessions",
    "attempts": "DELETE FROM attempts",
    "attempt_topics": "DELETE FROM attempt_topics",
    "topic_state": "DELETE FROM topic_state",
    "confusions": "DELETE FROM confusions",
    "notes": "DELETE FROM notes",
    "study_log": "DELETE FROM study_log",
    "events": "DELETE FROM events",
}

INSERT_SQL: dict[str, str] = {
    "settings": "INSERT INTO settings (key, value) VALUES (:key, :value)",
    "plan_versions": "INSERT INTO plan_versions (id, created_at, reason, plan_json) "
                     "VALUES (:id, :created_at, :reason, :plan_json)",
    "lesson_progress": "INSERT INTO lesson_progress (lesson_id, status, started_at, completed_at, sections_seen, "
                       "time_spent_sec, check_session_id, test_session_id) VALUES (:lesson_id, :status, "
                       ":started_at, :completed_at, :sections_seen, :time_spent_sec, :check_session_id, "
                       ":test_session_id)",
    "sessions": "INSERT INTO sessions (id, kind, status, created_at, completed_at, lesson_id, title, config_json, "
                "items_json, position, time_limit_sec, deadline_at, score, total, result_json) VALUES (:id, :kind, "
                ":status, :created_at, :completed_at, :lesson_id, :title, :config_json, :items_json, :position, "
                ":time_limit_sec, :deadline_at, :score, :total, :result_json)",
    "attempts": "INSERT INTO attempts (id, session_id, session_kind, question_id, objective_id, topics_json, "
                "answered_at, answered_on, response_json, correct, score, confidence, time_taken_sec, difficulty, "
                "qtype, style, timed, chosen_concept, correct_concept, misconception, dont_know) VALUES (:id, "
                ":session_id, :session_kind, :question_id, :objective_id, :topics_json, :answered_at, :answered_on, "
                ":response_json, :correct, :score, :confidence, :time_taken_sec, :difficulty, :qtype, :style, "
                ":timed, :chosen_concept, :correct_concept, :misconception, :dont_know)",
    "attempt_topics": "INSERT INTO attempt_topics (attempt_id, topic_id) VALUES (:attempt_id, :topic_id)",
    "topic_state": "INSERT INTO topic_state (topic_id, level, lesson_seen, srs_interval, srs_ease, srs_reps, "
                   "srs_due, srs_last_update, lapses, updated_at) VALUES (:topic_id, :level, :lesson_seen, "
                   ":srs_interval, :srs_ease, :srs_reps, :srs_due, :srs_last_update, :lapses, :updated_at)",
    "confusions": "INSERT INTO confusions (chosen_concept, correct_concept, count, last_at, last_drill_at) "
                  "VALUES (:chosen_concept, :correct_concept, :count, :last_at, :last_drill_at)",
    "notes": "INSERT INTO notes (id, kind, lesson_id, topic_id, prompt, body, self_rating, created_at, updated_at) "
             "VALUES (:id, :kind, :lesson_id, :topic_id, :prompt, :body, :self_rating, :created_at, :updated_at)",
    "study_log": "INSERT INTO study_log (id, day, activity, ref, seconds, created_at) "
                 "VALUES (:id, :day, :activity, :ref, :seconds, :created_at)",
    "events": "INSERT INTO events (id, at, kind, detail_json) VALUES (:id, :at, :kind, :detail_json)",
}


def utcnow() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def db_path() -> Path:
    env = os.environ.get("SECPLUS_DB")
    return Path(env) if env else DEFAULT_DB


def backup_dir(path: Path | None = None) -> Path:
    return (path or db_path()).parent / "backups"


def connect(path: Path | None = None) -> sqlite3.Connection:
    p = path or db_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(p, timeout=10, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA synchronous = NORMAL")
    return conn


def init_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    row = conn.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()
    if row is None:
        conn.execute("INSERT INTO meta(key, value) VALUES ('schema_version', ?)", (str(SCHEMA_VERSION),))
        conn.execute("INSERT OR IGNORE INTO meta(key, value) VALUES ('created_at', ?)", (utcnow(),))
    elif int(row["value"]) > SCHEMA_VERSION:
        raise RuntimeError(
            f"progress database schema {row['value']} is newer than this application ({SCHEMA_VERSION}); "
            "update the application rather than downgrading the database"
        )
    conn.commit()


class DatabaseUnavailable(RuntimeError):
    """The database exists but cannot be opened right now (locked, permissions). Not corruption."""


def integrity_ok(path: Path) -> bool:
    """True if the file passes PRAGMA integrity_check. Raises DatabaseUnavailable if it is merely
    locked or cannot be opened, so a busy database is never mistaken for a corrupt one."""
    if not path.exists():
        return True
    try:
        c = sqlite3.connect(path, timeout=10)
        try:
            res = c.execute("PRAGMA integrity_check").fetchone()
            c.execute("SELECT count(*) FROM sqlite_master").fetchone()
        finally:
            c.close()
        return bool(res) and res[0] == "ok"
    except sqlite3.OperationalError as e:
        msg = str(e).lower()
        if "locked" in msg or "unable to open" in msg or "busy" in msg or "readonly" in msg:
            raise DatabaseUnavailable(f"The progress database is in use or cannot be opened: {e}") from e
        return False
    except sqlite3.DatabaseError:
        return False


def _stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")


def backup(conn: sqlite3.Connection, path: Path | None = None, label: str = "auto") -> Path:
    """Copy the live database to backups/ using SQLite's online backup API (temp file, then rename)."""
    bdir = backup_dir(path)
    bdir.mkdir(parents=True, exist_ok=True)
    dest = bdir / f"progress-{_stamp()}-{label}.db"
    tmp = dest.with_suffix(".tmp")
    target = sqlite3.connect(tmp)
    try:
        conn.backup(target)
    finally:
        target.close()
    os.replace(tmp, dest)
    prune_backups(bdir)
    return dest


def list_backups(path: Path | None = None) -> list[Path]:
    bdir = backup_dir(path)
    if not bdir.exists():
        return []
    return sorted(bdir.glob("progress-*.db"), key=lambda p: p.name, reverse=True)


def _label(p: Path) -> str:
    return p.stem.rsplit("-", 1)[-1]


def prune_backups(bdir: Path, keep: int = BACKUP_KEEP) -> None:
    """Keep the newest `keep` backups of each label, so routine startup backups can never push out
    manual, pre-import or pre-restore safety backups."""
    by_label: dict[str, list[Path]] = {}
    for f in sorted(bdir.glob("progress-*.db"), key=lambda p: p.name, reverse=True):
        by_label.setdefault(_label(f), []).append(f)
    for files in by_label.values():
        for old in files[keep:]:
            try:
                old.unlink()
            except OSError:
                pass


def open_database(path: Path | None = None) -> tuple[sqlite3.Connection, list[str]]:
    """Open (and if necessary recover) the progress database. Returns (connection, notices)."""
    p = path or db_path()
    notices: list[str] = []
    if p.exists() and not integrity_ok(p):
        quarantined = p.with_name(f"corrupt-{_stamp()}-{p.name}")
        shutil.move(str(p), quarantined)
        for side in (p.with_name(p.name + "-wal"), p.with_name(p.name + "-shm")):
            if side.exists():
                shutil.move(str(side), quarantined.with_name(quarantined.name + side.name[len(p.name):]))
        notices.append(f"The progress database failed its integrity check and was moved to {quarantined} "
                       "(kept, not deleted).")
        restored = False
        for b in list_backups(p):
            try:
                good = integrity_ok(b)
            except DatabaseUnavailable:
                good = False
            if good:
                shutil.copy2(b, p)
                notices.append(f"Progress was restored from backup {b.name}. Activity after that backup is not included.")
                restored = True
                break
        if not restored:
            notices.append("No valid backup was found, so a new empty progress database was created.")
    conn = connect(p)
    init_schema(conn)
    for n in notices:
        log_event(conn, "recovery", {"message": n})
    return conn, notices


def log_event(conn: sqlite3.Connection, kind: str, detail: dict[str, Any]) -> None:
    conn.execute("INSERT INTO events(at, kind, detail_json) VALUES (?, ?, ?)", (utcnow(), kind, json.dumps(detail)))
    conn.commit()


# --------------------------------------------------------------------------- settings

def get_settings(conn: sqlite3.Connection) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for row in conn.execute("SELECT key, value FROM settings"):
        out[row["key"]] = json.loads(row["value"])
    return out


def set_settings(conn: sqlite3.Connection, values: dict[str, Any]) -> None:
    for k, v in values.items():
        conn.execute("INSERT INTO settings(key, value) VALUES (?, ?) "
                     "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (k, json.dumps(v)))
    conn.commit()


# --------------------------------------------------------------------------- export / import

def export_progress(conn: sqlite3.Connection) -> dict[str, Any]:
    data: dict[str, Any] = {"format": EXPORT_FORMAT, "schema_version": SCHEMA_VERSION, "exported_at": utcnow(),
                            "tables": {}}
    for table in USER_TABLES:
        rows = conn.execute(SELECT_SQL[table]).fetchall()
        data["tables"][table] = [dict(r) for r in rows]
    return data


JSON_COLUMNS = {"plan_versions": ["plan_json"], "lesson_progress": ["sections_seen"],
                "sessions": ["config_json", "items_json", "result_json"], "attempts": ["topics_json", "response_json"],
                "events": ["detail_json"], "settings": ["value"]}


def import_progress(conn: sqlite3.Connection, data: dict[str, Any], path: Path | None = None) -> Path:
    """Replace all progress with an export. Validated fully first; a backup is taken before writing."""
    if not isinstance(data, dict) or data.get("format") != EXPORT_FORMAT:
        raise ValueError("This file is not a progress export from this application.")
    version = data.get("schema_version")
    if not isinstance(version, int) or version < 1:
        raise ValueError("The export has no valid schema version.")
    if version > SCHEMA_VERSION:
        raise ValueError("This export was made by a newer version of the application.")
    tables = data.get("tables")
    if not isinstance(tables, dict):
        raise ValueError("The export has no tables.")
    missing = [t for t in USER_TABLES if t not in tables]
    if missing:
        raise ValueError(f"The export is incomplete; missing tables: {', '.join(missing)}")
    for t, cols in JSON_COLUMNS.items():
        for r in tables.get(t, []):
            for c in cols:
                v = r.get(c) if isinstance(r, dict) else None
                if v is not None:
                    try:
                        json.loads(v)
                    except (TypeError, ValueError) as e:
                        raise ValueError(f"Invalid data in {t}.{c}") from e
    for t, rows in tables.items():
        if t not in TABLE_COLUMNS:
            raise ValueError(f"Unknown table in export: {t}")
        if not isinstance(rows, list) or any(not isinstance(r, dict) for r in rows):
            raise ValueError(f"Malformed rows for table {t}")
        for r in rows:
            unknown = set(r) - set(TABLE_COLUMNS[t])
            if unknown:
                raise ValueError(f"Unknown columns in {t}: {sorted(unknown)}")
    saved = backup(conn, path, label="pre-import")
    try:
        conn.execute("BEGIN")
        conn.execute("PRAGMA defer_foreign_keys = ON")
        for t in reversed(USER_TABLES):
            conn.execute(DELETE_SQL[t])
        for t in USER_TABLES:
            for r in tables.get(t, []):
                params = {c: r.get(c) for c in TABLE_COLUMNS[t]}
                conn.execute(INSERT_SQL[t], params)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    log_event(conn, "import", {"backup": saved.name})
    return saved


def restore_backup(conn: sqlite3.Connection, backup_name: str, path: Path | None = None) -> Path:
    """Restore a named backup into the live database (taking a safety backup first)."""
    candidates = {b.name: b for b in list_backups(path)}
    if backup_name not in candidates:
        raise ValueError("Unknown backup.")
    src = candidates[backup_name]
    if not integrity_ok(src):
        raise ValueError("That backup failed its integrity check.")
    check = sqlite3.connect(src)
    try:
        row = check.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()
    except sqlite3.DatabaseError as e:
        raise ValueError("That backup is not a progress database.") from e
    finally:
        check.close()
    if row is None or int(row[0]) > SCHEMA_VERSION:
        raise ValueError("That backup was made by a newer version of the application or is incomplete.")
    saved = backup(conn, path, label="pre-restore")
    source = sqlite3.connect(src)
    try:
        source.backup(conn)
    finally:
        source.close()
    init_schema(conn)
    log_event(conn, "restore", {"from": backup_name, "safety_backup": saved.name})
    return saved
