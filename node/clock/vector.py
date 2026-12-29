from __future__ import annotations
 
import sqlite3
from typing import Iterable, Optional
 
 
class VectorClock:
    """Interface stub — Shafkath (Time and Ordering) implements compare() & persistence in Sprint 2."""
 
    def __init__(
        self,
        node_id: str,
        nodes: Iterable[str],
        db: Optional[sqlite3.Connection] = None,
    ) -> None:
        self.node_id = node_id
        self._v: dict[str, int] = {n: 0 for n in nodes}
        self._db = db
 
    @property
    def value(self) -> dict[str, int]:
        return dict(self._v)
 
    def tick(self) -> dict[str, int]:
        self._v[self.node_id] = self._v.get(self.node_id, 0) + 1
        return dict(self._v)
 
    def merge(self, other: Optional[dict[str, int]]) -> dict[str, int]:
        if other:
            for n, c in other.items():
                self._v[n] = max(self._v.get(n, 0), int(c))
        self._v[self.node_id] = self._v.get(self.node_id, 0) + 1
        return dict(self._v)
 
    def persist(self) -> None:
        pass
 
    @staticmethod
    def compare(a: dict[str, int], b: dict[str, int]) -> str:
        raise NotImplementedError("Implemented in Sprint 2 (shafkath/vector-clock)")
