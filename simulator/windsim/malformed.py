"""Deliberately invalid messages for the DLQ path (SPEC §7, SIM_MALFORMED_RATE).

Malformed messages are sent *in addition* to the regular samples, so the valid
data stream stays complete.
"""

import random
import uuid
from typing import Any

KINDS = ("negative_wind", "missing_timestamp", "unknown_turbine")


def make_malformed(sample: dict[str, Any], kind: str, rng: random.Random) -> dict[str, Any]:
    bad = dict(sample)
    if kind == "negative_wind":
        bad["wind_speed_ms"] = -round(rng.uniform(0.1, 10.0), 2)
    elif kind == "missing_timestamp":
        del bad["timestamp"]
    elif kind == "unknown_turbine":
        bad["turbine_id"] = str(uuid.UUID(int=rng.getrandbits(128), version=4))
    else:
        raise ValueError(f"unknown malformed kind {kind}")
    return bad


class MalformedInjector:
    """Own RNG, so changing the malformed rate never changes the healthy data."""

    def __init__(self, rate: float, seed: int) -> None:
        self._rate = rate
        self._rng = random.Random(seed)
        self.counts = dict.fromkeys(KINDS, 0)

    def extra_messages(self, samples: list[dict[str, Any]]) -> list[dict[str, Any]]:
        extras = []
        for sample in samples:
            if self._rng.random() < self._rate:
                kind = self._rng.choice(KINDS)
                self.counts[kind] += 1
                extras.append(make_malformed(sample, kind, self._rng))
        return extras
