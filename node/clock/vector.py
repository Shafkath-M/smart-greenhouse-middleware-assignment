from __future__ import annotations
 
import json
import sqlite3
from typing import Iterable, Optional
 
DEFAULT_BOOT_JUMP: int = 1000
 
 
class VectorClock:
    """Five-node vector clock with SQLite persistence (clock_state.vector)."""
 
    def __init__(
        self,
        node_id: str,
        nodes: Iterable[str],
        db: Optional[sqlite3.Connection] = None,
        boot_jump: int = DEFAULT_BOOT_JUMP,
    ) -> None:
        self.node_id = node_id
        self.nodes = tuple(nodes)
        if node_id not in self.nodes:
            self.nodes = (*self.nodes, node_id)
        self._db = db
        self._v: dict[str, int] = {n: 0 for n in self.nodes}
 
        if db is not None:
            saved = self._load_persisted(db)
            if saved:
                for n, count in saved.items():
                    self._v[n] = max(self._v.get(n, 0), int(count))
                # Jump own entry ahead if node had prior persisted activity
                if any(v > 0 for v in saved.values()):
                    self._v[self.node_id] = self._v.get(self.node_id, 0) + boot_jump
                    self.persist()
 
    @property
    def value(self) -> dict[str, int]:
        return dict(self._v)
 
    def tick(self) -> dict[str, int]:
        """Advance own counter for a local event or before sending a message."""
        self._v[self.node_id] = self._v.get(self.node_id, 0) + 1
        return dict(self._v)
 
    def merge(self, other: Optional[dict[str, int]]) -> dict[str, int]:
        """Take element-wise max with received vector, then increment own entry."""
        if other:
            for n, c in other.items():
                self._v[n] = max(self._v.get(n, 0), int(c))
        self._v[self.node_id] = self._v.get(self.node_id, 0) + 1
        return dict(self._v)
 
    def persist(self) -> None:
        """Save vector JSON into clock_state without overwriting lamport."""
        if self._db is None:
            return
        self._db.execute(
            "UPDATE clock_state SET vector = ? WHERE id = 1",
            (json.dumps(self._v),),
        )
        self._db.commit()
 
    @staticmethod
    def _load_persisted(db: sqlite3.Connection) -> dict[str, int]:
        row = db.execute("SELECT vector FROM clock_state WHERE id = 1").fetchone()
        if row is None:
            return {}
        raw = row["vector"] if isinstance(row, sqlite3.Row) else row[0]
        if not raw:
            return {}
        parsed = json.loads(raw)
        return {str(k): int(v) for k, v in parsed.items()} if isinstance(parsed, dict) else {}
 
    @staticmethod
    def compare(a: dict[str, int], b: dict[str, int]) -> str:
        """Return EQUAL, BEFORE, AFTER, or CONCURRENT across union of keys."""
        keys = set(a.keys()) | set(b.keys())
        le = all(int(a.get(k, 0)) <= int(b.get(k, 0)) for k in keys)
        ge = all(int(a.get(k, 0)) >= int(b.get(k, 0)) for k in keys)
        if le and ge:
            return "EQUAL"
        if le:
            return "BEFORE"
        if ge:
            return "AFTER"
        return "CONCURRENT"
