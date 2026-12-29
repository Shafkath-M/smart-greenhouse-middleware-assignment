from __future__ import annotations
 
from dataclasses import dataclass
 
 
@dataclass
class ActuatorState:
    """Tier-0 local actuator states owned exclusively by one zone."""
 
    pump_on: bool = False
    fan_on: bool = False
    lights_on: bool = False
    grant_remaining_liters: float = 0.0
    grant_initial_liters: float = 0.0
    grant_exhausted_flag: bool = False
 
    def add_grant(self, liters: float) -> None:
        if liters <= 0:
            raise ValueError("Grant liters must be positive")
        self.grant_remaining_liters += liters
        self.grant_initial_liters = max(self.grant_initial_liters, self.grant_remaining_liters)
        self.grant_exhausted_flag = False
 
    def consume_water(self, liters: float) -> bool:
        """Consume water only from a held grant; stops pump if empty."""
        if liters < 0:
            raise ValueError("Consumed liters cannot be negative")
        if self.grant_remaining_liters >= liters and liters > 0:
            self.grant_remaining_liters -= liters
            self.pump_on = True
            self.grant_exhausted_flag = False
            return True
        if liters > 0:
            self.grant_remaining_liters = 0.0
            self.pump_on = False
            self.grant_exhausted_flag = True
        return False
 
    def needs_refill_grant(self) -> bool:
        if self.grant_initial_liters <= 0:
            return True
        return (self.grant_remaining_liters / self.grant_initial_liters) < 0.20
 
    def to_dict(self) -> dict[str, bool | float]:
        return {
            "pump_on": self.pump_on,
            "fan_on": self.fan_on,
            "lights_on": self.lights_on,
            "grant_remaining_liters": round(self.grant_remaining_liters, 2),
            "grant_exhausted_flag": self.grant_exhausted_flag,
        }
