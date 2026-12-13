"""Bounded per-process fallback for short Redis outages."""
from threading import Lock
from time import monotonic

_lock = Lock()
_windows = {}


def permitted(key: str, limit: int, seconds: int) -> bool:
    now = monotonic()
    with _lock:
        if key not in _windows and len(_windows) >= 4096:
            for old in [k for k, (end, _) in _windows.items() if end <= now]:
                del _windows[old]
            if len(_windows) >= 4096:
                return False
        end, count = _windows.get(key, (0, 0))
        if now >= end:
            end, count = now + seconds, 0
        _windows[key] = end, count + 1
        return count < limit
