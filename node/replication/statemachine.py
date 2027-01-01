from __future__ import annotations
 
import copy
from typing import Any, Optional
 
from node.replication.dedupe import DedupeTable
 
 
class StateMachine:
    """Deterministic replicated state machine for Tier-2 shared decisions.
 
    STRICT RULE: apply() uses NO randomness, NO wall-clock time, NO network calls,
    and reads NOTHING outside the committed Raft log entry and current state.
    """
 
    def __init__(
        self,
        initial_water: float = 100.0,
        dedupe: Optional[DedupeTable] = None,
    ) -> None:
        self._initial_water = float(initial_water)
        self._dedupe = dedupe
        self.state: dict[str, Any] = {
            "reservoir": {
                "available": float(initial_water),
                "total_refilled": 0.0,
                "grants": {},  # grant_id -> {"zone", "liters", "request_id", "client_id"}
            },
            "vent_mode": {"mode": "OFF", "reason": "", "version": 0},
            "config": {},  # zone -> key -> {"value": Any, "version": int}
            "applied_index": 0,
        }
 
    def apply(self, entry: dict[str, Any]) -> dict[str, Any]:
        """Apply one committed Raft entry {'index', 'term', 'command'}."""
        idx = int(entry["index"])
        cmd = entry["command"]
        cmd_type = str(cmd.get("type", "NOOP"))
        client_id = cmd.get("client_id")
        request_id = cmd.get("request_id")
 
        # Exactly-once guard:
        # - Different log_idx => client retry; return cached result without re-applying.
        # - Same log_idx      => restart replay; rebuild in-memory state deterministically.
        if self._dedupe is not None and client_id and request_id:
            found = self._dedupe.get_with_index(client_id, request_id)
            if found is not None:
                cached_result, cached_log_idx = found
                if cached_log_idx != idx:
                    if idx > self.state["applied_index"]:
                        self.state["applied_index"] = idx
                    return dict(cached_result)
 
        if cmd_type == "NOOP":
            result: dict[str, Any] = {"ok": True, "type": "NOOP", "applied_index": idx}
 
        elif cmd_type == "ALLOCATE":
            zone = str(cmd.get("zone", ""))
            liters = float(cmd.get("liters", 0.0))
            if liters <= 0:
                result = {"ok": False, "error": "INVALID_AMOUNT", "applied_index": idx}
            elif self.state["reservoir"]["available"] >= liters:
                self.state["reservoir"]["available"] = round(
                    self.state["reservoir"]["available"] - liters, 6
                )
                grant_id = f"g{idx}"
                self.state["reservoir"]["grants"][grant_id] = {
                    "zone": zone,
                    "liters": liters,
                    "client_id": client_id,
                    "request_id": request_id,
                }
                result = {
                    "ok": True,
                    "grant_id": grant_id,
                    "liters": liters,
                    "available": self.state["reservoir"]["available"],
                    "applied_index": idx,
                }
            else:
                result = {
                    "ok": False,
                    "error": "INSUFFICIENT_WATER",
                    "available": self.state["reservoir"]["available"],
                    "applied_index": idx,
                }
 
        elif cmd_type == "REFILL":
            liters = float(cmd.get("liters", 0.0))
            if liters <= 0:
                result = {"ok": False, "error": "INVALID_AMOUNT", "applied_index": idx}
            else:
                self.state["reservoir"]["available"] = round(
                    self.state["reservoir"]["available"] + liters, 6
                )
                self.state["reservoir"]["total_refilled"] = round(
                    self.state["reservoir"]["total_refilled"] + liters, 6
                )
                result = {
                    "ok": True,
                    "available": self.state["reservoir"]["available"],
                    "applied_index": idx,
                }
 
        elif cmd_type == "SET_VENT_MODE":
            mode = str(cmd.get("mode", "OFF"))
            reason = str(cmd.get("reason", ""))
            next_version = int(self.state["vent_mode"]["version"]) + 1
            self.state["vent_mode"] = {
                "mode": mode,
                "reason": reason,
                "version": next_version,
            }
            result = {"ok": True, "vent_mode": copy.deepcopy(self.state["vent_mode"]), "applied_index": idx}
 
        elif cmd_type == "SET_THRESHOLD":
            zone = str(cmd.get("zone", ""))
            key = str(cmd.get("key", ""))
            value = cmd.get("value")
            expected_version = int(cmd.get("expected_version", 0))
 
            zone_cfg = self.state["config"].setdefault(zone, {})
            current = zone_cfg.get(key)
            current_version = int(current["version"]) if current is not None else 0
 
            if current_version != expected_version:
                result = {
                    "ok": False,
                    "error": "VERSION_MISMATCH",
                    "current_version": current_version,
                    "applied_index": idx,
                }
            else:
                new_version = current_version + 1
                zone_cfg[key] = {"value": value, "version": new_version}
                result = {
                    "ok": True,
                    "zone": zone,
                    "key": key,
                    "value": value,
                    "version": new_version,
                    "applied_index": idx,
                }
        else:
            result = {"ok": False, "error": f"UNKNOWN_COMMAND:{cmd_type}", "applied_index": idx}
 
        if idx > self.state["applied_index"]:
            self.state["applied_index"] = idx
 
        if self._dedupe is not None and client_id and request_id:
            self._dedupe.put(client_id, request_id, result, idx)
 
        return dict(result)
 
    def check_invariants(self) -> list[str]:
        """Return list of violated invariants (empty list = all valid)."""
        errors: list[str] = []
        available = float(self.state["reservoir"]["available"])
        total_refilled = float(self.state["reservoir"]["total_refilled"])
        grants_sum = sum(float(g["liters"]) for g in self.state["reservoir"]["grants"].values())
 
        if available < 0:
            errors.append(f"NEGATIVE_AVAILABLE:{available}")
 
        expected_total = self._initial_water + total_refilled
        actual_total = available + grants_sum
        if abs(expected_total - actual_total) > 1e-6:
            errors.append(f"WATER_LEDGER_MISMATCH:expected={expected_total},actual={actual_total}")
 
        return errors
 
    def snapshot(self) -> dict[str, Any]:
        return copy.deepcopy(self.state)
