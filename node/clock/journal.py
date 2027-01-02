from __future__ import annotations
 
import json
import sqlite3
from typing import Any, Optional
 
 
class EventJournal:
    """SQLite event journal recording causal metadata for every key node event."""
 
    def __init__(self, node_id: str, db: sqlite3.Connection) -> None:
        self.node_id = node_id
        self.db = db
 
    def record(
        self,
        event_type: str,
        detail: dict[str, Any],
        lamport: int,
        vector: Optional[dict[str, int]],
        wall_ts: float,
    ) -> int:
        """Insert one journal row and return its autoincrement id."""
        vector_json = json.dumps(vector) if vector is not None else None
        with self.db:
            cur = self.db.execute(
                """
                INSERT INTO journal (node, lamport, vector, wall_ts, event_type, detail)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    self.node_id,
                    int(lamport),
                    vector_json,
                    float(wall_ts),
                    str(event_type),
                    json.dumps(detail),
                ),
            )
        return int(cur.lastrowid)
 
    def list_events(self, limit: int = 200) -> list[dict[str, Any]]:
        """Return stored events ordered by insertion id ascending (most recent limit)."""
        rows = self.db.execute(
            """
            SELECT id, node, lamport, vector, wall_ts, event_type, detail
            FROM (
                SELECT id, node, lamport, vector, wall_ts, event_type, detail
                FROM journal
                ORDER BY id DESC
                LIMIT ?
            )
            ORDER BY id ASC
            """,
            (int(limit),),
        ).fetchall()
        out: list[dict[str, Any]] = []
        for r in rows:
            out.append({
                "id": int(r["id"]),
                "node": str(r["node"]),
                "lamport": int(r["lamport"]),
                "vector": json.loads(r["vector"]) if r["vector"] else None,
                "wall_ts": float(r["wall_ts"]),
                "event_type": str(r["event_type"]),
                "detail": json.loads(r["detail"]),
            })
        return out
 
    def count(self) -> int:
        row = self.db.execute("SELECT COUNT(*) FROM journal").fetchone()
        return int(row[0]) if row is not None else 0
