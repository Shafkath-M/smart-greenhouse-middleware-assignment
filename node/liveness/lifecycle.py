# Manage a node's lifecycle, including startup, active, and recovery states.

from __future__ import annotations
 
from node.models import LifecycleState, ZoneConnectivity
 
 
class LifecycleManager:
    """Interface stub — Sachala (Fault Tolerance) implements rejoin lifecycle in Sprint 4."""
 
    def __init__(self, node_id: str) -> None:
        self.node_id = node_id
        self.state: LifecycleState = LifecycleState.STARTING
        self.connectivity: ZoneConnectivity = ZoneConnectivity.CONNECTED
 
    def is_active(self) -> bool:
        return self.state == LifecycleState.ACTIVE
 
    def set_state(self, new_state: LifecycleState) -> None:
        self.state = new_state
