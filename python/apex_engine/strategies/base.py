"""Strategy interface and shared strategy validation."""

from abc import ABC, abstractmethod
from dataclasses import dataclass

import pandas as pd

from apex_engine.events.schemas import SignalEvent


@dataclass(frozen=True)
class StrategyMetadata:
    name: str
    description: str
    parameters: dict[str, object]
    assumptions: tuple[str, ...]
    required_fields: tuple[str, ...]


class StrategyInputError(ValueError):
    """Raised when strategy input data is invalid."""


class Strategy(ABC):
    """Base class for strategies that emit typed signal events."""

    metadata: StrategyMetadata

    @abstractmethod
    def generate_signals(self, market_data: pd.DataFrame) -> list[SignalEvent]:
        """Generate typed signals from chronologically ordered market data."""

    def validate_market_data(self, market_data: pd.DataFrame) -> pd.DataFrame:
        if market_data.empty:
            return market_data.copy()

        missing = set(self.metadata.required_fields).difference(market_data.columns)
        if missing:
            raise StrategyInputError(
                f"{self.metadata.name} missing required fields: {', '.join(sorted(missing))}"
            )

        return market_data.sort_values(["symbol", "timestamp_ns"], ignore_index=True).copy()


def clamp_strength_bps(value: float, max_abs_bps: int = 10_000) -> int:
    """Convert a floating signal magnitude into bounded basis points."""
    if pd.isna(value):
        return 0
    return int(max(-max_abs_bps, min(max_abs_bps, round(value))))

