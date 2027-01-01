from __future__ import annotations
 
import asyncio
from dataclasses import dataclass
from typing import Any, Callable, Optional
 
from node.zone.actuators import ActuatorState
from node.zone.sensors import SensorReading, SensorSimulator
 
 
@dataclass
class ZoneThresholds:
    min_moisture_pct: float = 40.0
    max_temp_c: float = 28.0
    min_light_lux: float = 250.0
    water_per_tick_liters: float = 1.0
 
 
class ZoneController:
    """Tier-0 local control loop owned exclusively by one zone.
 
    Local rules never wait on the network. When a zone is disconnected,
    it keeps controlling fans/lights and consumes only its held water grant.
    """
 
    def __init__(
        self,
        zone_id: str,
        simulator: SensorSimulator,
        actuators: ActuatorState,
        thresholds: Optional[ZoneThresholds] = None,
        on_reading: Optional[Callable[[SensorReading, dict[str, Any]], None]] = None,
        on_need_water: Optional[Callable[[str], None]] = None,
    ) -> None:
        self.zone_id = zone_id
        self.simulator = simulator
        self.actuators = actuators
        self.thresholds = thresholds or ZoneThresholds()
        self.on_reading = on_reading
        self.on_need_water = on_need_water
        self.latest_reading: Optional[SensorReading] = None
        self.last_events: list[str] = []
 
    def evaluate(self, reading: SensorReading) -> list[str]:
        """Apply local rules to one reading and return emitted event names."""
        events: list[str] = []
        self.latest_reading = reading
 
        # Fan control (local only, no consensus needed)
        if reading.temperature_c > self.thresholds.max_temp_c:
            if not self.actuators.fan_on:
                events.append("FAN_ON")
            self.actuators.fan_on = True
        else:
            if self.actuators.fan_on:
                events.append("FAN_OFF")
            self.actuators.fan_on = False
 
        # Grow lights (local only)
        self.actuators.lights_on = reading.light_lux < self.thresholds.min_light_lux
 
        # Pump control strictly against held water grant
        if reading.soil_moisture_pct < self.thresholds.min_moisture_pct:
            ok = self.actuators.consume_water(self.thresholds.water_per_tick_liters)
            if ok:
                events.append("PUMP_ON")
            else:
                events.append("GRANT_EXHAUSTED")
        else:
            if self.actuators.pump_on:
                events.append("PUMP_OFF")
            self.actuators.pump_on = False
 
        # Signal best-effort grant refill request when grant drops below 20%
        if self.actuators.needs_refill_grant() and self.on_need_water is not None:
            self.on_need_water(self.zone_id)
            events.append("GRANT_REFILL_NEEDED")
 
        self.last_events = events
        return events
 
    def step(self) -> tuple[SensorReading, list[str]]:
        """Generate one sensor reading, apply local rules, and invoke callback."""
        reading = self.simulator.next_reading()
        events = self.evaluate(reading)
        if self.on_reading is not None:
            self.on_reading(reading, self.status())
        return reading, events
 
    def status(self) -> dict[str, Any]:
        return {
            "zone_id": self.zone_id,
            "latest_reading": self.latest_reading.to_dict() if self.latest_reading else None,
            "actuators": self.actuators.to_dict(),
            "last_events": list(self.last_events),
        }
 
    async def run_loop(self, interval_ms: int = 1000, stop_event: Optional[asyncio.Event] = None) -> None:
        """Async background loop using asyncio.sleep (never blocks event loop)."""
        interval_s = max(0.05, interval_ms / 1000.0)
        while stop_event is None or not stop_event.is_set():
            self.step()
            await asyncio.sleep(interval_s)
