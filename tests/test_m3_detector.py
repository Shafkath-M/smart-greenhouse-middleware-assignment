from __future__ import annotations
 
import httpx
 
from node.liveness.detector import FailureDetector
from node.transport import Transport
 
 
class FakeClock:
    def __init__(self, start: float = 100.0) -> None:
        self.t = start
 
    def mono(self) -> float:
        return self.t
 
    def advance(self, seconds: float) -> None:
        self.t += seconds
 
 
def test_suspect_dead_and_leader_suspected_events() -> None:
    clock = FakeClock()
    events: list[tuple[str, str]] = []
    det = FailureDetector(
        node_id="zone-a",
        peers=["hub", "zone-a", "zone-b"],
        suspect_ms=2000,
        dead_ms=10000,
        mono_fn=clock.mono,
        leader_id_fn=lambda: "zone-b",
    )
    det.subscribe(lambda ev, peer: events.append((ev, peer)))
 
    clock.advance(2.1)
    det.heard_from("hub")
    det.evaluate_states()
    assert det.get_peer_states()["hub"] == "ALIVE"
    assert det.get_peer_states()["zone-b"] == "SUSPECT"
    assert ("SUSPECTED", "zone-b") in events
    assert ("LEADER_SUSPECTED", "zone-b") in events
    assert det.reachable_set() == {"zone-a", "hub"}
 
    clock.advance(8.0)
    det.heard_from("hub")
    det.evaluate_states()
    assert det.get_peer_states()["zone-b"] == "DEAD"
    assert ("DEAD", "zone-b") in events
 
 
def test_three_beat_hysteresis_before_recovery() -> None:
    clock = FakeClock()
    events: list[tuple[str, str]] = []
    det = FailureDetector(
        node_id="zone-a",
        peers=["zone-a", "zone-c"],
        suspect_ms=2000,
        dead_ms=10000,
        recovery_beats=3,
        mono_fn=clock.mono,
    )
    det.subscribe(lambda ev, peer: events.append((ev, peer)))
 
    clock.advance(2.5)
    det.evaluate_states()
    assert det.get_peer_states()["zone-c"] == "SUSPECT"
 
    # First two heartbeats must NOT mark ALIVE yet
    det.heard_from("zone-c")
    assert det.get_peer_states()["zone-c"] == "SUSPECT"
    det.heard_from("zone-c")
    assert det.get_peer_states()["zone-c"] == "SUSPECT"
 
    # Third consecutive heartbeat completes recovery
    det.heard_from("zone-c")
    assert det.get_peer_states()["zone-c"] == "ALIVE"
    assert ("RECOVERED", "zone-c") in events
 
 
async def test_heartbeat_round_handles_blocked_peer_and_resets_streak() -> None:
    clock = FakeClock()
 
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"ok": True})
 
    transport = Transport(
        node_id="zone-a",
        peers={"hub": "http://hub:8000", "zone-b": "http://zone-b:8000"},
        http_transport=httpx.MockTransport(handler),
    )
    det = FailureDetector(
        node_id="zone-a",
        peers=["hub", "zone-a", "zone-b"],
        transport=transport,
        suspect_ms=2000,
        dead_ms=10000,
        recovery_beats=3,
        mono_fn=clock.mono,
    )
 
    transport.set_fault("zone-b", "block")
    clock.advance(2.5)
    await det.heartbeat_round()
    assert det.get_peer_states()["hub"] == "ALIVE"
    assert det.get_peer_states()["zone-b"] == "SUSPECT"
 
    # Unblock zone-b: takes 3 consecutive successful rounds to recover
    transport.set_fault("zone-b", "clear")
    await det.heartbeat_round()
    assert det.get_peer_states()["zone-b"] == "SUSPECT"
    # Simulate a dropped ping breaking the streak -> must restart at 0
    transport.set_fault("zone-b", "drop", prob=1.0)
    await det.heartbeat_round()
    transport.set_fault("zone-b", "clear")
    await det.heartbeat_round()
    await det.heartbeat_round()
    assert det.get_peer_states()["zone-b"] == "SUSPECT"
    await det.heartbeat_round()
    assert det.get_peer_states()["zone-b"] == "ALIVE"
    await transport.close()
