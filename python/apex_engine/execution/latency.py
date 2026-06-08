"""Latency model for simulated execution."""

from dataclasses import dataclass

NS_PER_MS = 1_000_000


@dataclass(frozen=True)
class LatencyModel:
    latency_ms: int = 0

    def apply(self, timestamp_ns: int) -> int:
        if self.latency_ms < 0:
            raise ValueError("latency_ms must be nonnegative")
        return timestamp_ns + self.latency_ms * NS_PER_MS

