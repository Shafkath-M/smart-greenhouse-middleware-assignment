from __future__ import annotations
 
import sqlite3
from collections import OrderedDict
from typing import Any, Iterable, Optional
 
from node.clock import timeutil
from node.clock.journal import EventJournal
from node.clock.lamport import LamportClock
from node.clock.vector import VectorClock
from node.config import ALL_NODES
from node.models import Envelope
 
 
class ClockService:
    """Single owner of logical/wall clock stamping, merging, and event journaling."""
 
    def __init__(
        self,
        node_id: str,
        db: sqlite3.Connection,
        nodes: Iterable[str] = ALL_NODES,
        max_seen_ids: int = 5000,
    ) -> None:
        self.node_id = node_id
        self.db = db
        self.lamport = LamportClock(db=db)
        self.vector = VectorClock(node_id=node_id, nodes=nodes, db=db)
        self.journal = EventJournal(node_id=node_id, db=db)
        self._max_seen_ids = max(1, int(max_seen_ids))
        self._seen_msg_ids: OrderedDict[str, None] = OrderedDict()
 
    def _remember_msg_id(self, msg_id: str) -> bool:
        """Return True if msg_id is NEW, False if duplicate."""
        if msg_id in self._seen_msg_ids:
            return False
        self._seen_msg_ids[msg_id] = None
        while len(self._seen_msg_ids) > self._max_seen_ids:
            self._seen_msg_ids.popitem(last=False)
        return True
 
    def stamp_outgoing(self, env: Envelope) -> Envelope:
        """Tick both logical clocks and stamp outgoing envelope metadata."""
        lamport_val = self.lamport.tick()
        vector_val = self.vector.tick()
        wall_val = timeutil.now()
        self.lamport.persist()
        self.vector.persist()
        return env.model_copy(
            update={
                "lamport": lamport_val,
                "vector": vector_val,
                "wall_ts": wall_val,
            }
        )
 
    def merge_incoming(self, env: Envelope) -> bool:
        """Merge incoming envelope clocks. Returns False if duplicate msg_id."""
        if not self._remember_msg_id(env.msg_id):
            return False
        self.lamport.merge(env.lamport)
        self.vector.merge(env.vector)
        self.lamport.persist()
        self.vector.persist()
        return True
 
    def record_event(self, event_type: str, detail: Optional[dict[str, Any]] = None) -> int:
        """Tick logical clocks for a local significant event and persist to journal."""
        lamport_val = self.lamport.tick()
        vector_val = self.vector.tick()
        wall_val = timeutil.now()
        self.lamport.persist()
        self.vector.persist()
        return self.journal.record(
            event_type=event_type,
            detail=detail or {},
            lamport=lamport_val,
            vector=vector_val,
            wall_ts=wall_val,
        )
 
    def set_offset(self, offset_s: float) -> None:
        timeutil.set_offset(offset_s)
        self.record_event("CLOCK_OFFSET_SET", {"offset_s": float(offset_s)})
 
    def get_offset(self) -> float:
        return timeutil.get_offset()
 
    def status(self) -> dict[str, Any]:
        return {
            "lamport": self.lamport.value,
            "vector": self.vector.value,
            "wall_ts": timeutil.now(),
            "clock_offset_s": timeutil.get_offset(),
            "journal_count": self.journal.count(),
        }
