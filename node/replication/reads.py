from __future__ import annotations
 
from typing import Any
 
from node.models import ReadLevel
 
 
class ReadService:
    """Interface stub — Bimsara (Replication and Consistency) implements reads in Sprint 3."""
 
    async def read(self, key: str, level: ReadLevel = ReadLevel.STRONG) -> dict[str, Any]:
        raise NotImplementedError("Implemented in Sprint 3 (bimsara/reads)")