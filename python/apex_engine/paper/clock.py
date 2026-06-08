"""Deterministic paper-trading clock."""

from dataclasses import dataclass

NS_PER_SECOND = 1_000_000_000


@dataclass
class PaperClock:
    """Simple deterministic simulated clock."""

    start_ns: int = 0
    step_seconds: int = 1
    current_step: int = 0

    def now_ns(self) -> int:
        return self.start_ns + self.current_step * self.step_seconds * NS_PER_SECOND

    def tick(self) -> int:
        self.current_step += 1
        return self.now_ns()

