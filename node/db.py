from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from node.config import ALL_NODES

SCHEMA_SQL = """
-- Member 2: Consensus (Raft)
CREATE TABLE IF NOT EXISTS raft_meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS raft_log (
    idx     INTEGER PRIMARY KEY,
    term    INTEGER NOT NULL,
    command TEXT NOT NULL,
    lamport INTEGER NOT NULL DEFAULT 0
);

-- Member 4: Replication & Consistency
CREATE TABLE IF NOT EXISTS dedupe (
    client_id  TEXT NOT NULL,
    request_id TEXT NOT NULL,
    result     TEXT NOT NULL,
    log_idx    INTEGER NOT NULL,
    PRIMARY KEY (client_id, request_id)
);

CREATE TABLE IF NOT EXISTS state_snapshot (
    id            INTEGER PRIMARY KEY,
    applied_index INTEGER NOT NULL,
    state         TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS telemetry (
    zone    TEXT NOT NULL,
    seq     INTEGER NOT NULL,
    wall_ts REAL NOT NULL,
    lamport INTEGER NOT NULL,
    vector  TEXT,
    data    TEXT NOT NULL,
    PRIMARY KEY (zone, seq)
);

-- Member 3: Fault Tolerance (Store-and-forward outbox)
CREATE TABLE IF NOT EXISTS outbox (
    seq     INTEGER PRIMARY KEY,
    payload TEXT NOT NULL,
    acked   INTEGER NOT NULL DEFAULT 0
);

-- Member 1: Time & Ordering
CREATE TABLE IF NOT EXISTS journal (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    node       TEXT NOT NULL,
    lamport    INTEGER NOT NULL,
    vector     TEXT,
    wall_ts    REAL NOT NULL,
    event_type TEXT NOT NULL,
    detail     TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS clock_state (
    id      INTEGER PRIMARY KEY CHECK (id = 1),
    lamport INTEGER NOT NULL,
    vector  TEXT NOT NULL
);
"""


def open_connection(db_path: Path, synchronous: str = "NORMAL") -> sqlite3.Connection:
    """Open a SQLite connection in WAL mode. Use synchronous='FULL' for Raft writes."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA busy_timeout=5000;")
    conn.execute(f"PRAGMA synchronous={synchronous};")
    return conn


def init_db(db_path: Path) -> sqlite3.Connection:
    """Initialize schema, Raft sentinel entry (index=0, term=0), and initial clock row."""
    conn = open_connection(db_path, synchronous="NORMAL")
    conn.executescript(SCHEMA_SQL)

    # 1-based Raft log sentinel at index 0, term 0
    sentinel_cmd = json.dumps({"type": "NOOP", "sentinel": True})
    conn.execute(
        "INSERT OR IGNORE INTO raft_log (idx, term, command, lamport) VALUES (0, 0, ?, 0)",
        (sentinel_cmd,),
    )

    # Initial persisted clock state (both Lamport and 5-node Vector)
    zero_vector = json.dumps({node: 0 for node in ALL_NODES})
    conn.execute(
        "INSERT OR IGNORE INTO clock_state (id, lamport, vector) VALUES (1, 0, ?)",
        (zero_vector,),
    )

    conn.commit()
    return conn