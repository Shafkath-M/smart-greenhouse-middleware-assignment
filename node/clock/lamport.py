from __future__ import annotations
 
import sqlite3
from typing import Optional
 
DEFAULT_BOOT_JUMP: int = 1000
 
 
class LamportClock:
    """Logical Lamport clock with optional SQLite persistence (clock_state table)."""
 
    def __init__(
        self,
        start: int = 0,
        db: Optional[sqlite3.Connection] = None,
        boot_jump: int = DEFAULT_BOOT_JUMP,
    ) -> None:
        self._db = db
        if db is not None:
            saved = self._load_persisted(db)
            if saved > 0:
                self._t = saved + boot_jump
                self.persist()
            else:
                self._t = max(0, start)
        else:
            self._t = max(0, start)
 
    @property
    def value(self) -> int:
        return self._t
 
    def tick(self) -> int:
        """Advance clock for a local event or before sending a message."""
        self._t += 1
        return self._t
 
    def merge(self, received: int) -> int:
        """Advance clock upon receiving a message carrying received timestamp."""
        self._t = max(self._t, int(received)) + 1
        return self._t
 
    def persist(self) -> None:
        """Save current Lamport value into clock_state without overwriting vector."""
        if self._db is None:
            return
        self._db.execute(
            "UPDATE clock_state SET lamport = ? WHERE id = 1",
            (self._t,),
        )
        self._db.commit()
 
    @staticmethod
    def _load_persisted(db: sqlite3.Connection) -> int:
        row = db.execute("SELECT lamport FROM clock_state WHERE id = 1").fetchone()
        if row is None:
            return 0
        return int(row["lamport"] if isinstance(row, sqlite3.Row) else row[0])
