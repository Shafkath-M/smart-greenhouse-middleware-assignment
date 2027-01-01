from __future__ import annotations
 
from pathlib import Path
 
from node.db import init_db
from node.hub.history import TelemetryHistory
from node.zone.actuators import ActuatorState
from node.zone.controller import ZoneController, ZoneThresholds
from node.zone.sensors import SensorReading, SensorSimulator
 
 
def test_zone_controller_local_rules_and_grant_safety() -> None:
    refill_calls: list[str] = []
    act = ActuatorState()
    act.add_grant(1.5)
    sim = SensorSimulator(zone_id="zone-a", seed=7)
    ctrl = ZoneController(
        zone_id="zone-a",
        simulator=sim,
        actuators=act,
        thresholds=ZoneThresholds(min_moisture_pct=40.0, max_temp_c=28.0, min_light_lux=250.0, water_per_tick_liters=1.0),
        on_need_water=refill_calls.append,
    )
 
    hot_dry = SensorReading(seq=1, zone="zone-a", temperature_c=31.0, humidity_pct=40.0, soil_moisture_pct=25.0, light_lux=100.0)
    ev1 = ctrl.evaluate(hot_dry)
    assert "FAN_ON" in ev1
    assert "PUMP_ON" in ev1
    assert act.fan_on is True
    assert act.lights_on is True
    assert act.grant_remaining_liters == 0.5
 
    # Next tick cannot draw 1.0 L from 0.5 L -> stops pump safely
    ev2 = ctrl.evaluate(hot_dry)
    assert "GRANT_EXHAUSTED" in ev2
    assert act.pump_on is False
    assert act.grant_exhausted_flag is True
    assert "zone-a" in refill_calls
 
 
def test_history_idempotent_insert_and_contiguous_ack(tmp_path: Path) -> None:
    db = init_db(tmp_path / "hub.db")
    history = TelemetryHistory(db)
 
    batch_1 = [
        {"seq": 1, "lamport": 2, "wall_ts": 100.0, "data": {"temperature_c": 24.0}},
        {"seq": 2, "lamport": 3, "wall_ts": 101.0, "data": {"temperature_c": 24.5}},
        {"seq": 4, "lamport": 5, "wall_ts": 103.0, "data": {"temperature_c": 25.5}},  # gap at 3!
    ]
    ack = history.insert_batch("zone-a", batch_1)
    assert ack == 2  # must NOT skip missing seq 3
    assert history.count_readings("zone-a") == 3
 
    # Re-sending seq 1 and 2 must be ignored (no duplicates)
    ack_dup = history.insert_batch("zone-a", batch_1[:2])
    assert ack_dup == 2
    assert history.count_readings("zone-a") == 3
 
    # Filling the gap (seq 3) advances contiguous ack straight to 4
    ack_healed = history.insert_batch("zone-a", [{"seq": 3, "lamport": 4, "wall_ts": 102.0, "data": {"temperature_c": 25.0}}])
    assert ack_healed == 4
    assert history.high_water_marks() == {"zone-a": 4}
    assert len(history.get_readings("zone-a", after_seq=2)) == 2
    db.close()
