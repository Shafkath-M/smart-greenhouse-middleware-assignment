from __future__ import annotations
 
import json
import sqlite3
from typing import Any
 
 
class TelemetryHistory:
    """Hub SQLite store for Tier-1 telemetry with idempotent (zone, seq) inserts."""
 
    def __init__(self, db: sqlite3.Connection) -> None:
        self.db = db
 
    def insert_batch(self, zone: str, readings: list[dict[str, Any]]) -> int:
        """Insert readings idempotently and return highest contiguous seq for zone."""
        if readings:
            with self.db:
                for item in readings:
                    seq = int(item["seq"])
                    wall_ts = float(item.get("wall_ts", 0.0))
                    lamport = int(item.get("lamport", 0))
                    vector_raw = item.get("vector")
                    vector_json = json.dumps(vector_raw) if vector_raw is not None else None
                    data = item.get("data", item)
                    self.db.execute(
                        """
                        INSERT OR IGNORE INTO telemetry (zone, seq, wall_ts, lamport, vector, data)
                        VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (zone, seq, wall_ts, lamport, vector_json, json.dumps(data)),
                    )
        return self.highest_contiguous_seq(zone)
 
    def highest_contiguous_seq(self, zone: str) -> int:
        """Return largest N such that seq 1..N are all present (0 if seq 1 missing)."""
        rows = self.db.execute(
            "SELECT seq FROM telemetry WHERE zone = ? ORDER BY seq ASC",
            (zone,),
        ).fetchall()
        expected = 1
        for row in rows:
            seq = int(row["seq"] if isinstance(row, sqlite3.Row) else row[0])
            if seq == expected:
                expected += 1
            elif seq > expected:
                break
        return expected - 1
 
    def high_water_marks(self) -> dict[str, int]:
        """Return {zone: highest_contiguous_seq} for anti-entropy digests."""
        rows = self.db.execute("SELECT DISTINCT zone FROM telemetry ORDER BY zone ASC").fetchall()
        result: dict[str, int] = {}
        for row in rows:
            zone = str(row["zone"] if isinstance(row, sqlite3.Row) else row[0])
            result[zone] = self.highest_contiguous_seq(zone)
        return result
 
    def get_readings(self, zone: str, after_seq: int = 0, limit: int = 100) -> list[dict[str, Any]]:
        rows = self.db.execute(
            """
            SELECT zone, seq, wall_ts, lamport, vector, data
            FROM telemetry
            WHERE zone = ? AND seq > ?
            ORDER BY seq ASC
            LIMIT ?
            """,
            (zone, int(after_seq), int(limit)),
        ).fetchall()
        out: list[dict[str, Any]] = []
        for r in rows:
            out.append({
                "zone": r["zone"],
                "seq": int(r["seq"]),
                "wall_ts": float(r["wall_ts"]),
                "lamport": int(r["lamport"]),
                "vector": json.loads(r["vector"]) if r["vector"] else None,
                "data": json.loads(r["data"]),
            })
        return out
 
    def count_readings(self, zone: str | None = None) -> int:
        if zone is None:
            row = self.db.execute("SELECT COUNT(*) FROM telemetry").fetchone()
        else:
            row = self.db.execute("SELECT COUNT(*) FROM telemetry WHERE zone = ?", (zone,)).fetchone()
        return int(row[0]) if row is not None else 0
