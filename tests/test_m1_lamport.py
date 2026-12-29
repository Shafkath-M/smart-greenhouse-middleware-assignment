from __future__ import annotations
 
from pathlib import Path
 
from node.clock import timeutil
from node.clock.lamport import LamportClock
from node.db import init_db
 
 
def test_timeutil_skew_does_not_affect_mono() -> None:
    timeutil.reset_offset()
    w0 = timeutil.now()
    m0 = timeutil.mono()
 
    timeutil.set_offset(5.0)
    assert timeutil.get_offset() == 5.0
    assert (timeutil.now() - w0) >= 4.5
 
    # Monotonic clock must never jump by the injected +5 s skew
    assert (timeutil.mono() - m0) < 1.0
 
    timeutil.set_offset(-5.0)
    assert (timeutil.now() - w0) <= -4.5
    timeutil.reset_offset()
 
 
def test_lamport_tick_and_merge_rules() -> None:
    c = LamportClock(start=0)
    assert c.value == 0
    assert c.tick() == 1
    assert c.tick() == 2
 
    # Receiving a higher timestamp jumps to received + 1
    assert c.merge(10) == 11
    # Receiving a lower timestamp still advances local by 1
    assert c.merge(4) == 12
 
 
def test_lamport_persists_and_jumps_on_restart(tmp_path: Path) -> None:
    db_path = tmp_path / "zone-b.db"
    db = init_db(db_path)
 
    c1 = LamportClock(db=db)
    assert c1.value == 0  # first boot (saved = 0)
    c1.tick()
    c1.merge(42)
    c1.persist()
    assert c1.value == 43
    db.close()
 
    # Simulate crash & restart from persisted SQLite volume
    db2 = init_db(db_path)
    c2 = LamportClock(db=db2, boot_jump=1000)
    assert c2.value == 1043
    assert c2.tick() == 1044
    db2.close()
