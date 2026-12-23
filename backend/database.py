"""SQLite relational database layer for FIXORA.

Provides schema initialization, foreign-key enforcement, indexes, and safe
connection/transaction helpers. Uses parameterized queries everywhere.
"""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

from backend.config import DB_PATH


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def get_connection(db_path: Path | str | None = None) -> sqlite3.Connection:
    target = Path(db_path) if db_path else DB_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target), timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA busy_timeout = 10000;")
    return conn


@contextmanager
def db_session(db_path: Path | str | None = None) -> Iterator[sqlite3.Connection]:
    conn = get_connection(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_code TEXT NOT NULL UNIQUE,
    full_name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    phone TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK(role IN ('citizen', 'admin')),
    neighborhood TEXT DEFAULT '',
    preferred_language TEXT NOT NULL DEFAULT 'en' CHECK(preferred_language IN ('en', 'te')),
    is_synthetic INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS incident_groups (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    group_code TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    summary TEXT NOT NULL DEFAULT '',
    category TEXT NOT NULL,
    neighborhood TEXT NOT NULL,
    latitude REAL NOT NULL,
    longitude REAL NOT NULL,
    status TEXT NOT NULL DEFAULT 'Submitted',
    priority_score REAL NOT NULL DEFAULT 0.0,
    priority_level TEXT NOT NULL DEFAULT 'Medium',
    support_count INTEGER NOT NULL DEFAULT 1,
    is_recurring INTEGER NOT NULL DEFAULT 0,
    source_type TEXT NOT NULL DEFAULT 'ai_detected' CHECK(source_type IN ('ground_truth_seed', 'ai_detected', 'admin_verified')),
    is_synthetic INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS complaints (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    complaint_code TEXT NOT NULL UNIQUE,
    user_id INTEGER NOT NULL,
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    normalized_text TEXT NOT NULL DEFAULT '',
    category TEXT NOT NULL,
    language TEXT NOT NULL DEFAULT 'en' CHECK(language IN ('en', 'te', 'mixed')),
    status TEXT NOT NULL DEFAULT 'Submitted',
    priority_score REAL NOT NULL DEFAULT 0.0,
    priority_level TEXT NOT NULL DEFAULT 'Medium',
    neighborhood TEXT NOT NULL,
    location_description TEXT NOT NULL DEFAULT '',
    latitude REAL NOT NULL,
    longitude REAL NOT NULL,
    incident_group_id INTEGER,
    ground_truth_label TEXT,
    is_recurring INTEGER NOT NULL DEFAULT 0,
    support_count INTEGER NOT NULL DEFAULT 1,
    resolution_notes TEXT NOT NULL DEFAULT '',
    assigned_to TEXT NOT NULL DEFAULT '',
    is_synthetic INTEGER NOT NULL DEFAULT 1,
    idempotency_key TEXT UNIQUE,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    resolved_at TEXT,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (incident_group_id) REFERENCES incident_groups(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS complaint_photos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    complaint_id INTEGER NOT NULL,
    file_path TEXT NOT NULL,
    original_name TEXT NOT NULL,
    caption TEXT NOT NULL DEFAULT '',
    is_synthetic INTEGER NOT NULL DEFAULT 0,
    uploaded_at TEXT NOT NULL,
    FOREIGN KEY (complaint_id) REFERENCES complaints(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS complaint_supports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    complaint_id INTEGER NOT NULL,
    incident_group_id INTEGER,
    user_id INTEGER NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    UNIQUE(complaint_id, user_id),
    FOREIGN KEY (complaint_id) REFERENCES complaints(id) ON DELETE CASCADE,
    FOREIGN KEY (incident_group_id) REFERENCES incident_groups(id) ON DELETE SET NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS duplicate_suggestions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_complaint_id INTEGER NOT NULL,
    target_complaint_id INTEGER NOT NULL,
    incident_group_id INTEGER,
    semantic_score REAL NOT NULL,
    geo_distance_meters REAL NOT NULL,
    geo_score REAL NOT NULL,
    combined_score REAL NOT NULL,
    explanation TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'Pending' CHECK(status IN ('Pending', 'Approved', 'Rejected', 'Auto-Flagged')),
    reviewed_by INTEGER,
    reviewed_at TEXT,
    review_note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    UNIQUE(source_complaint_id, target_complaint_id),
    FOREIGN KEY (source_complaint_id) REFERENCES complaints(id) ON DELETE CASCADE,
    FOREIGN KEY (target_complaint_id) REFERENCES complaints(id) ON DELETE CASCADE,
    FOREIGN KEY (incident_group_id) REFERENCES incident_groups(id) ON DELETE SET NULL,
    FOREIGN KEY (reviewed_by) REFERENCES users(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS status_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    complaint_id INTEGER NOT NULL,
    old_status TEXT,
    new_status TEXT NOT NULL,
    changed_by INTEGER,
    note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    FOREIGN KEY (complaint_id) REFERENCES complaints(id) ON DELETE CASCADE,
    FOREIGN KEY (changed_by) REFERENCES users(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS notifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    complaint_id INTEGER,
    title TEXT NOT NULL,
    message TEXT NOT NULL,
    notif_type TEXT NOT NULL DEFAULT 'info',
    is_read INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (complaint_id) REFERENCES complaints(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS feedback (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    complaint_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    resolution_confirmed INTEGER NOT NULL CHECK(resolution_confirmed IN (0, 1)),
    rating INTEGER NOT NULL CHECK(rating BETWEEN 1 AND 5),
    comments TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    UNIQUE(complaint_id, user_id),
    FOREIGN KEY (complaint_id) REFERENCES complaints(id) ON DELETE CASCADE,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS app_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_complaints_category ON complaints(category);
CREATE INDEX IF NOT EXISTS idx_complaints_status ON complaints(status);
CREATE INDEX IF NOT EXISTS idx_complaints_neighborhood ON complaints(neighborhood);
CREATE INDEX IF NOT EXISTS idx_complaints_user ON complaints(user_id);
CREATE INDEX IF NOT EXISTS idx_complaints_group ON complaints(incident_group_id);
CREATE INDEX IF NOT EXISTS idx_complaints_gt ON complaints(ground_truth_label);
CREATE INDEX IF NOT EXISTS idx_complaints_created ON complaints(created_at);
CREATE INDEX IF NOT EXISTS idx_dup_status ON duplicate_suggestions(status);
CREATE INDEX IF NOT EXISTS idx_dup_source ON duplicate_suggestions(source_complaint_id);
CREATE INDEX IF NOT EXISTS idx_notifications_user ON notifications(user_id, is_read);
CREATE INDEX IF NOT EXISTS idx_status_history_complaint ON status_history(complaint_id);
"""


def init_db(db_path: Path | str | None = None) -> None:
    """Create database tables and indexes if they do not already exist."""
    with db_session(db_path) as conn:
        conn.executescript(SCHEMA_SQL)


def reset_db(db_path: Path | str | None = None) -> None:
    """Explicitly drop and recreate all tables. Use only for demo reset."""
    target = Path(db_path) if db_path else DB_PATH
    with db_session(target) as conn:
        conn.execute("PRAGMA foreign_keys = OFF;")
        tables = [
            "feedback",
            "notifications",
            "status_history",
            "duplicate_suggestions",
            "complaint_supports",
            "complaint_photos",
            "complaints",
            "incident_groups",
            "users",
            "app_meta",
        ]
        for t in tables:
            conn.execute(f"DROP TABLE IF EXISTS {t};")
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.executescript(SCHEMA_SQL)


def get_table_counts(db_path: Path | str | None = None) -> dict[str, int]:
    tables = [
        "users",
        "complaints",
        "incident_groups",
        "complaint_photos",
        "complaint_supports",
        "duplicate_suggestions",
        "status_history",
        "notifications",
        "feedback",
    ]
    counts: dict[str, int] = {}
    with db_session(db_path) as conn:
        for t in tables:
            counts[t] = conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
    return counts


def sanitize_user(row: sqlite3.Row | dict) -> dict:
    """Return safe public user fields without password hash."""
    d = dict(row)
    d.pop("password_hash", None)
    return d
