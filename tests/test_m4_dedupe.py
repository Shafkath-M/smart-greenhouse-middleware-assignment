from __future__ import annotations
 
from pathlib import Path
 
from node.db import init_db
from node.replication.dedupe import DedupeTable
from node.replication.statemachine import StateMachine
 
 
def test_retried_allocate_returns_cached_result_without_double_charge(tmp_path: Path) -> None:
    db = init_db(tmp_path / "node.db")
    dedupe = DedupeTable(db)
    sm = StateMachine(initial_water=100.0, dedupe=dedupe)
 
    first = sm.apply({
        "index": 1, "term": 1,
        "command": {"type": "ALLOCATE", "zone": "zone-a", "liters": 40, "client_id": "c1", "request_id": "req-17"},
    })
    assert first["ok"] is True
    assert first["grant_id"] == "g1"
    assert sm.state["reservoir"]["available"] == 60.0
 
    # Retried request arrives on new leader at log index 2
    retry = sm.apply({
        "index": 2, "term": 2,
        "command": {"type": "ALLOCATE", "zone": "zone-a", "liters": 40, "client_id": "c1", "request_id": "req-17"},
    })
    assert retry == first  # original grant g1 returned
    assert sm.state["reservoir"]["available"] == 60.0  # NOT 20.0!
    assert sm.state["applied_index"] == 2
    assert dedupe.count() == 1
    assert sm.check_invariants() == []
    db.close()
 
 
def test_crash_restart_replay_rebuilds_exact_state(tmp_path: Path) -> None:
    db_path = tmp_path / "node.db"
    log = [
        {"index": 1, "term": 1, "command": {"type": "ALLOCATE", "zone": "zone-a", "liters": 30, "client_id": "c1", "request_id": "r1"}},
        {"index": 2, "term": 1, "command": {"type": "REFILL", "liters": 50, "client_id": "op", "request_id": "r2"}},
        {"index": 3, "term": 1, "command": {"type": "ALLOCATE", "zone": "zone-b", "liters": 40, "client_id": "c2", "request_id": "r3"}},
    ]
 
    db1 = init_db(db_path)
    sm1 = StateMachine(initial_water=100.0, dedupe=DedupeTable(db1))
    for entry in log:
        sm1.apply(entry)
    snap_before = sm1.snapshot()
    assert snap_before["reservoir"]["available"] == 80.0
    db1.close()
 
    # Simulate crash & restart: fresh in-memory StateMachine replays log 1..3
    db2 = init_db(db_path)
    sm2 = StateMachine(initial_water=100.0, dedupe=DedupeTable(db2))
    for entry in log:
        sm2.apply(entry)
    assert sm2.snapshot() == snap_before
    assert sm2.check_invariants() == []
    db2.close()
