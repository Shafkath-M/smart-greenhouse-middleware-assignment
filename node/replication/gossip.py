from __future__ import annotations
 
from typing import Any
 
 
class GossipService:
    """Interface stub — Bimsara (Replication and Consistency) implements gossip in Sprint 4."""
 
    async def gossip_once(self) -> None:
        pass
 
    def handle_gossip(self, summaries: dict[str, Any]) -> dict[str, Any]:
        return {"ok": True}
 
    def handle_digest(self, high_water_marks: dict[str, int]) -> dict[str, Any]:
        return {"missing": []}