from __future__ import annotations
 
import json
import sqlite3
from typing import Any, Optional
 
 
class DedupeTable:
    """SQLite-backed exactly-once deduplication table keyed by (client_id, request_id)."""
 
    def __init__(self, db: sqlite3.Connection) -> None:
        self.db = db
 
    def get(self, client_id: str, request_id: str) -> Optional[dict[str, Any]]:
        """Return cached result dict if present, else None."""
        entry = self.get_with_index(client_id, request_id)
        return entry[0] if entry is not None else None
 
    def get_with_index(self, client_id: str, request_id: str) -> Optional[tuple[dict[str, Any], int]]:
        """Return (result_dict, log_idx) so StateMachine distinguishes retry vs replay."""
        row = self.db.execute(
            """
            SELECT result, log_idx FROM dedupe
            WHERE client_id = ? AND request_id = ?
            """,
            (str(client_id), str(request_id)),
        ).fetchone()
        if row is None:
            return None
        result_raw = row["result"] if isinstance(row, sqlite3.Row) else row[0]
        log_idx = row["log_idx"] if isinstance(row, sqlite3.Row) else row[1]
        return json.loads(result_raw), int(log_idx)
 
    def put(self, client_id: str, request_id: str, result: dict[str, Any], log_idx: int) -> None:
        """Persist result for (client_id, request_id) at committed log_idx."""
        with self.db:
            self.db.execute(
                """
                INSERT OR REPLACE INTO dedupe (client_id, request_id, result, log_idx)
                VALUES (?, ?, ?, ?)
                """,
                (str(client_id), str(request_id), json.dumps(result), int(log_idx)),
            )
 
    def count(self) -> int:
        row = self.db.execute("SELECT COUNT(*) FROM dedupe").fetchone()
        return int(row[0]) if row is not None else 0
 
    def all_entries(self) -> list[dict[str, Any]]:
        """Used by /admin/dump and the invariant checker."""
        rows = self.db.execute(
            "SELECT client_id, request_id, result, log_idx FROM dedupe ORDER BY log_idx ASC"
        ).fetchall()
        return [
            {
                "client_id": str(r["client_id"]),
                "request_id": str(r["request_id"]),
                "result": json.loads(r["result"]),
                "log_idx": int(r["log_idx"]),
            }
            for r in rows
        ]
