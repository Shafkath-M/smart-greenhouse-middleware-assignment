from __future__ import annotations
 
import asyncio
import uuid
from typing import Callable, Optional
 
from node.clock import timeutil
from node.models import Envelope, PeerState
from node.transport import PeerUnreachableError, Transport
 
DetectorCallback = Callable[[str, str], None]  # (event_name, peer_id)
 
 
class FailureDetector:
    """All-to-all monotonic heartbeat failure detector with recovery hysteresis.
 
    States per peer:
      - ALIVE: heard within suspect_ms
      - SUSPECT: silent >= suspect_ms (and < dead_ms)
      - DEAD: silent >= dead_ms
      - Returning from SUSPECT/DEAD -> ALIVE requires recovery_beats consecutive heartbeats.
    """
 
    def __init__(
        self,
        node_id: str,
        peers: list[str],
        transport: Optional[Transport] = None,
        heartbeat_ms: int = 500,
        suspect_ms: int = 2000,
        dead_ms: int = 10000,
        recovery_beats: int = 3,
        ping_timeout_s: float = 0.3,
        mono_fn: Callable[[], float] = timeutil.mono,
        leader_id_fn: Optional[Callable[[], Optional[str]]] = None,
    ) -> None:
        self.node_id = node_id
        self.peers: list[str] = [p for p in peers if p != node_id]
        self._transport = transport
        self.heartbeat_ms = int(heartbeat_ms)
        self.suspect_ms = int(suspect_ms)
        self.dead_ms = int(dead_ms)
        self.recovery_beats = max(1, int(recovery_beats))
        self.ping_timeout_s = float(ping_timeout_s)
        self._mono = mono_fn
        self._leader_id_fn = leader_id_fn
 
        now_m = self._mono()
        self._states: dict[str, PeerState] = {p: PeerState.ALIVE for p in self.peers}
        self._last_heard: dict[str, float] = {p: now_m for p in self.peers}
        self._recovery_streak: dict[str, int] = {p: 0 for p in self.peers}
        self._callbacks: list[DetectorCallback] = []
        self.emitted_events: list[tuple[str, str]] = []
 
    def subscribe(self, callback: DetectorCallback) -> None:
        """Subscribe to SUSPECTED, DEAD, RECOVERED, and LEADER_SUSPECTED events."""
        self._callbacks.append(callback)
 
    def _emit(self, event: str, peer: str) -> None:
        self.emitted_events.append((event, peer))
        for cb in list(self._callbacks):
            cb(event, peer)
 
    def heard_from(self, peer: str) -> None:
        """Record any received message from peer as a sign of life."""
        if peer not in self._states:
            return
        self._last_heard[peer] = self._mono()
        if self._states[peer] == PeerState.ALIVE:
            self._recovery_streak[peer] = 0
            return
 
        # Hysteresis: require consecutive heartbeats before marking ALIVE again
        self._recovery_streak[peer] += 1
        if self._recovery_streak[peer] >= self.recovery_beats:
            self._states[peer] = PeerState.ALIVE
            self._recovery_streak[peer] = 0
            self._emit("RECOVERED", peer)
 
    def evaluate_states(self) -> None:
        """Evaluate silence duration for every peer using monotonic time."""
        now_m = self._mono()
        current_leader = self._leader_id_fn() if self._leader_id_fn is not None else None
 
        for peer in self.peers:
            silence_ms = (now_m - self._last_heard[peer]) * 1000.0
            state = self._states[peer]
 
            if silence_ms >= self.dead_ms and state != PeerState.DEAD:
                self._states[peer] = PeerState.DEAD
                self._recovery_streak[peer] = 0
                self._emit("DEAD", peer)
                if current_leader == peer:
                    self._emit("LEADER_SUSPECTED", peer)
            elif silence_ms >= self.suspect_ms and state == PeerState.ALIVE:
                self._states[peer] = PeerState.SUSPECT
                self._recovery_streak[peer] = 0
                self._emit("SUSPECTED", peer)
                if current_leader == peer:
                    self._emit("LEADER_SUSPECTED", peer)
 
    def reachable_set(self) -> set[str]:
        """Return self plus all peers currently considered ALIVE."""
        alive = {p for p, s in self._states.items() if s == PeerState.ALIVE}
        alive.add(self.node_id)
        return alive
 
    def get_peer_states(self) -> dict[str, str]:
        return {p: s.value for p, s in self._states.items()}
 
    def last_heard_ms_ago(self, peer: str) -> float:
        if peer not in self._last_heard:
            return float("inf")
        return max(0.0, (self._mono() - self._last_heard[peer]) * 1000.0)
 
    async def ping_peer(self, peer: str) -> bool:
        """Send one heartbeat ping to peer via Transport. Never raises."""
        if self._transport is None:
            return False
        env = Envelope(
            msg_id=uuid.uuid4().hex,
            sender=self.node_id,
            type="HEARTBEAT",
            payload={},
        )
        try:
            await self._transport.send(
                peer,
                "/liveness/heartbeat",
                env,
                timeout=self.ping_timeout_s,
            )
            self.heard_from(peer)
            return True
        except PeerUnreachableError:
            # Break recovery streak if a ping fails while peer is SUSPECT/DEAD
            if self._states.get(peer) != PeerState.ALIVE:
                self._recovery_streak[peer] = 0
            return False
 
    async def heartbeat_round(self) -> None:
        """Ping all peers concurrently with short timeouts, then update states."""
        if self.peers and self._transport is not None:
            await asyncio.gather(
                *(self.ping_peer(p) for p in self.peers),
                return_exceptions=True,
            )
        self.evaluate_states()
 
    async def run_loop(self, stop_event: Optional[asyncio.Event] = None) -> None:
        """Background heartbeat loop using asyncio.sleep (never blocks loop)."""
        interval_s = max(0.05, self.heartbeat_ms / 1000.0)
        while stop_event is None or not stop_event.is_set():
            await self.heartbeat_round()
            await asyncio.sleep(interval_s)
