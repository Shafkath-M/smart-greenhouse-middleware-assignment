from __future__ import annotations
 
from node.replication.statemachine import StateMachine
 
 
def test_allocate_race_never_goes_negative() -> None:
    sm = StateMachine(initial_water=100.0)
 
    r1 = sm.apply({
        "index": 1, "term": 1,
        "command": {"type": "ALLOCATE", "zone": "zone-a", "liters": 60, "client_id": "c1", "request_id": "r1"},
    })
    r2 = sm.apply({
        "index": 2, "term": 1,
        "command": {"type": "ALLOCATE", "zone": "zone-b", "liters": 60, "client_id": "c2", "request_id": "r2"},
    })
 
    assert r1["ok"] is True
    assert r1["grant_id"] == "g1"
    assert r2["ok"] is False
    assert r2["error"] == "INSUFFICIENT_WATER"
    assert sm.state["reservoir"]["available"] == 40.0
    assert sm.check_invariants() == []
 
 
def test_refill_and_cas_threshold_conflict() -> None:
    sm = StateMachine(initial_water=10.0)
    sm.apply({"index": 1, "term": 1, "command": {"type": "REFILL", "liters": 50}})
    assert sm.state["reservoir"]["available"] == 60.0
 
    # First CAS edit (expected_version=0) succeeds -> version 1
    ok = sm.apply({
        "index": 2, "term": 1,
        "command": {"type": "SET_THRESHOLD", "zone": "zone-a", "key": "max_temp", "value": 30, "expected_version": 0},
    })
    assert ok["ok"] is True
    assert ok["version"] == 1
 
    # Conflicting CAS edit with stale expected_version=0 is cleanly rejected
    stale = sm.apply({
        "index": 3, "term": 1,
        "command": {"type": "SET_THRESHOLD", "zone": "zone-a", "key": "max_temp", "value": 28, "expected_version": 0},
    })
    assert stale["ok"] is False
    assert stale["error"] == "VERSION_MISMATCH"
    assert sm.state["config"]["zone-a"]["max_temp"] == {"value": 30, "version": 1}
    assert sm.check_invariants() == []
 
 
def test_determinism_across_two_replicas() -> None:
    log = [
        {"index": 1, "term": 1, "command": {"type": "NOOP"}},
        {"index": 2, "term": 1, "command": {"type": "ALLOCATE", "zone": "zone-a", "liters": 30, "client_id": "c1", "request_id": "a1"}},
        {"index": 3, "term": 1, "command": {"type": "SET_VENT_MODE", "mode": "HIGH", "reason": "overheat"}},
        {"index": 4, "term": 1, "command": {"type": "REFILL", "liters": 20}},
    ]
    sm_a = StateMachine(initial_water=100.0)
    sm_b = StateMachine(initial_water=100.0)
    for entry in log:
        assert sm_a.apply(entry) == sm_b.apply(entry)
    assert sm_a.snapshot() == sm_b.snapshot()
    assert sm_a.check_invariants() == []