from __future__ import annotations
 
import time
 
# ONLY file in the entire repository allowed to call time.time().
_offset_s: float = 0.0
 
 
def now() -> float:
    """Wall-clock seconds + injectable skew offset. Logging and display ONLY."""
    return time.time() + _offset_s
 
 
def set_offset(seconds: float) -> None:
    """Inject artificial clock skew in seconds (positive or negative)."""
    global _offset_s
    _offset_s = float(seconds)
 
 
def get_offset() -> float:
    """Return currently injected wall-clock skew offset in seconds."""
    return _offset_s
 
 
def reset_offset() -> None:
    """Clear injected wall-clock skew."""
    global _offset_s
    _offset_s = 0.0
 
 
def mono() -> float:
    """Monotonic clock seconds. Use for ALL timers, timeouts, and staleness."""
    return time.monotonic()
