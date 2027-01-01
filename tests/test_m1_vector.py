from __future__ import annotations
 
from pathlib import Path
 
from node.clock.lamport import LamportClock
from node.clock.vector import VectorClock
from node.config import ALL_NODES
from node.db import init_db
 
 
def test_vector_clock_causal_ordering() -> None:
    va = VectorClock("zone-a", ALL_NODES)
    vb = VectorClock("zone-b", ALL_NODES)
 
    t1 = va.tick()
    assert VectorClock.compare(t1, t1) == "EQUAL"
 
    # zone-b receives message from zone-a -> causally AFTER
    t2 = vb.merge(t1)
    assert VectorClock.compare(t1, t2) == "BEFORE"
    assert VectorClock.compare(t2, t1) == "AFTER"
 
 
def test_vector_clock_detects_concurrent_events() -> None:
    va = VectorClock("zone-a", ALL_NODES)
    vb = VectorClock("zone-b", ALL_NODES)
 
    # Partitioned zones tick independently without exchanging messages
    e_a = va.tick()
    e_b = vb.tick()
    assert VectorClock.compare(e_a, e_b) == "CONCURRENT"
    assert VectorClock.compare(e_b, e_a) == "CONCURRENT"
 
    # Once zone-a merges e_b, the new event is causally AFTER both
    e_c = va.merge(e_b)
    assert VectorClock.compare(e_a, e_c) == "BEFORE"
    assert VectorClock.compare(e_b, e_c) == "BEFORE"
 
 
def test_vector_persistence_preserves_lamport_and_jumps_on_restart(tmp_path: Path) -> None:
    db_path = tmp_path / "zone-b.db"
    db = init_db(db_path)
 
    lamport = LamportClock(db=db)
    lamport.merge(25)
    lamport.persist()
 
    vc1 = VectorClock("zone-b", ALL_NODES, db=db)
    vc1.merge({"hub": 4, "zone-a": 7, "zone-b": 0, "zone-c": 0, "zone-d": 0})
    vc1.persist()
    before_crash = vc1.value
    assert before_crash["zone-a"] == 7
    assert before_crash["zone-b"] == 1
    db.close()
 
    # Restart node from persisted SQLite volume
    db2 = init_db(db_path)
    lamport2 = LamportClock(db=db2, boot_jump=1000)
    vc2 = VectorClock("zone-b", ALL_NODES, db=db2, boot_jump=1000)
 
    assert lamport2.value == 1026
    assert vc2.value["zone-a"] == 7
    assert vc2.value["hub"] == 4
    assert vc2.value["zone-b"] == 1001
    assert VectorClock.compare(before_crash, vc2.value) == "BEFORE"
    db2.close()
