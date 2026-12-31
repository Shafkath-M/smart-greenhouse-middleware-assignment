# Track whether other nodes are alive or failed.

from typing import Callable
 
from node.models import PeerState
 
 
class FailureDetector:
    """Interface stub — Sachala (Fault Tolerance) implements 500 ms heartbeats & hysteresis in Sprint 2."""
 
    def __init__(self, node_id: str, peers: list[str]) -> None:
        self.node_id = node_id
        self._states: dict[str, PeerState] = {p: PeerState.ALIVE for p in peers if p != node_id}
        self._callbacks: list[Callable[[str, str], None]] = []
 
    def heard_from(self, peer: str) -> None:
        if peer in self._states:
            self._states[peer] = PeerState.ALIVE
 
    def reachable_set(self) -> set[str]:
        alive = {p for p, s in self._states.items() if s == PeerState.ALIVE}
        alive.add(self.node_id)
        return alive
 
    def get_peer_states(self) -> dict[str, str]:
        return {p: s.value for p, s in self._states.items()}
 
    def subscribe(self, callback: Callable[[str, str], None]) -> None:
        self._callbacks.append(callback)