"""Bounded, process-local measurements for the pilot dashboard."""
from collections import defaultdict, deque
from math import ceil
from threading import Lock

_samples = defaultdict(lambda: deque(maxlen=1000))
_lock = Lock()


def record_request(route, elapsed_ms):
    with _lock:
        _samples[route].append(elapsed_ms)


def snapshot():
    with _lock:
        rows = {key: sorted(values) for key, values in _samples.items()}
    return [{"route": key, "samples": len(values),
             "medianMs": round(values[ceil(len(values) * .5) - 1], 1),
             "p95Ms": round(values[ceil(len(values) * .95) - 1], 1)}
            for key, values in sorted(rows.items()) if values]
