from __future__ import annotations
 
import random
from dataclasses import dataclass
 
 
@dataclass
class SensorReading:
    seq: int
    zone: str
    temperature_c: float
    humidity_pct: float
    soil_moisture_pct: float
    light_lux: float
 
    def to_dict(self) -> dict[str, float | int | str]:
        return {
            "seq": self.seq,
            "zone": self.zone,
            "temperature_c": round(self.temperature_c, 2),
            "humidity_pct": round(self.humidity_pct, 2),
            "soil_moisture_pct": round(self.soil_moisture_pct, 2),
            "light_lux": round(self.light_lux, 1),
        }
 
 
class SensorSimulator:
    """Simple deterministic-seedable random walk simulator for one zone."""
 
    def __init__(self, zone_id: str, seed: int | None = None, start_seq: int = 0) -> None:
        self.zone_id = zone_id
        self._rng = random.Random(seed)
        self._seq = start_seq
        self.temperature_c = 24.0
        self.humidity_pct = 60.0
        self.soil_moisture_pct = 45.0
        self.light_lux = 500.0
 
    @staticmethod
    def _clamp(value: float, low: float, high: float) -> float:
        return max(low, min(high, value))
 
    def next_reading(self) -> SensorReading:
        self._seq += 1
        self.temperature_c = self._clamp(self.temperature_c + self._rng.uniform(-0.8, 0.8), 10.0, 45.0)
        self.humidity_pct = self._clamp(self.humidity_pct + self._rng.uniform(-2.0, 2.0), 20.0, 95.0)
        self.soil_moisture_pct = self._clamp(self.soil_moisture_pct + self._rng.uniform(-2.5, 1.5), 5.0, 95.0)
        self.light_lux = self._clamp(self.light_lux + self._rng.uniform(-25.0, 25.0), 0.0, 1000.0)
        return SensorReading(
            seq=self._seq,
            zone=self.zone_id,
            temperature_c=self.temperature_c,
            humidity_pct=self.humidity_pct,
            soil_moisture_pct=self.soil_moisture_pct,
            light_lux=self.light_lux,
        )
