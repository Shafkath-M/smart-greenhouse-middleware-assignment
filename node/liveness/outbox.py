# Temporarily store telemetry messages when communication is unavailable, then forward them when connectivity returns.from __future__ import annotations
 

from __future__ import annotations
 
import sqlite3
from typing import Any
 
 
class TelemetryOutbox:
    """Interface stub — Sachala (Fault Tolerance) implements store-and-forward outbox in Sprint 3."""

    def __init__(self, zone_id: str, db: sqlite3.Connection, max_items: int = 2000) -> None:
            self.zone_id = zone_id
            self.db = db
            self.max_items = max_items
    
    def enqueue(self, seq: int, payload: dict[str, Any]) -> None:
        pass

    async def flush_once(self) -> int:
        return 0
