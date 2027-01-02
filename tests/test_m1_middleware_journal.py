from __future__ import annotations
 
from pathlib import Path
 
from node.clock import timeutil
from node.clock.middleware import ClockService
from node.clock.vector import VectorClock
from node.db import init_db
from node.models import Envelope
 
 
def test_stamp_and_merge_preserve_causality_and_dedupe_msg_id(tmp_path: Path) -> None:
    timeutil.reset_offset()
    db_a = init_db(tmp_path / "zone-a.db")
    db_b = init_db(tmp_path / "zone-b.db")
    clk_a = ClockService("zone-a", db_a)
    clk_b = ClockService("zone-b", db_b)
 
    raw = Envelope(msg_id="msg-1", sender="zone-a", type="HEARTBEAT", payload={})
    stamped = clk_a.stamp_outgoing(raw)
    assert stamped.lamport == 1
    assert stamped.vector["zone-a"] == 1
 
    # First delivery advances zone-b causally AFTER zone-a
    assert clk_b.merge_incoming(stamped) is True
    assert clk_b.lamport.value == 2
    assert VectorClock.compare(stamped.vector, clk_b.vector.value) == "BEFORE"
 
    # Duplicate delivery is ignored (clocks must NOT advance again)
    assert clk_b.merge_incoming(stamped) is False
    assert clk_b.lamport.value == 2
    db_a.close()
    db_b.close()
 
 
def test_journal_records_events_and_skew_offset(tmp_path: Path) -> None:
    timeutil.reset_offset()
    db = init_db(tmp_path / "zone-b.db")
    clk = ClockService("zone-b", db)
 
    base_wall = timeutil.now()
    clk.set_offset(5.0)
    clk.record_event("ALERT", {"temp_c": 34.0})
 
    events = clk.journal.list_events()
    assert len(events) == 2
    assert events[0]["event_type"] == "CLOCK_OFFSET_SET"
    assert events[1]["event_type"] == "ALERT"
    assert events[1]["lamport"] > events[0]["lamport"]
    assert (events[1]["wall_ts"] - base_wall) >= 4.5
    timeutil.reset_offset()
    db.close()
