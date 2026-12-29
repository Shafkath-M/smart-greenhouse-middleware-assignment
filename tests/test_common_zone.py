from __future__ import annotations
 
from node.zone.actuators import ActuatorState
from node.zone.sensors import SensorSimulator
 
 
def test_sensor_simulator_increments_seq_and_clamps() -> None:
    sim = SensorSimulator(zone_id="zone-a", seed=42)
    r1 = sim.next_reading()
    r2 = sim.next_reading()
    assert r1.seq == 1
    assert r2.seq == 2
    assert r1.zone == "zone-a"
    assert 10.0 <= r2.temperature_c <= 45.0
    assert 5.0 <= r2.soil_moisture_pct <= 95.0
 
 
def test_actuator_stops_pump_when_grant_exhausted() -> None:
    act = ActuatorState()
    assert act.needs_refill_grant() is True
 
    act.add_grant(10.0)
    assert act.consume_water(6.0) is True
    assert act.pump_on is True
    assert act.grant_remaining_liters == 4.0
 
    assert act.consume_water(5.0) is False
    assert act.pump_on is False
    assert act.grant_remaining_liters == 0.0
    assert act.grant_exhausted_flag is True
 
 
def test_actuator_refill_trigger_below_20_percent() -> None:
    act = ActuatorState()
    act.add_grant(10.0)
    act.consume_water(8.5)
    assert act.needs_refill_grant() is True
