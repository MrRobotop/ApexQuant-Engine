"""Momentum strategy using trailing returns."""

import pandas as pd

from apex_engine.events.schemas import SignalDirection, SignalEvent
from apex_engine.strategies.base import Strategy, StrategyMetadata, clamp_strength_bps


class MomentumStrategy(Strategy):
    """Emit trend-following signals from trailing close-to-close returns."""

    def __init__(self, lookback: int = 20, threshold_bps: int = 50) -> None:
        if lookback < 1:
            raise ValueError("lookback must be at least 1")
        if threshold_bps < 0:
            raise ValueError("threshold_bps must be nonnegative")

        self.lookback = lookback
        self.threshold_bps = threshold_bps
        self.metadata = StrategyMetadata(
            name="momentum",
            description="Trend-following strategy based on trailing lookback returns.",
            parameters={"lookback": lookback, "threshold_bps": threshold_bps},
            assumptions=(
                "Uses only trailing close prices.",
                "Signals are generated after the lookback window exists.",
                "Synthetic demo signals are not performance claims.",
            ),
            required_fields=("symbol", "timestamp_ns", "close"),
        )

    def generate_signals(self, market_data: pd.DataFrame) -> list[SignalEvent]:
        frame = self.validate_market_data(market_data)
        if frame.empty:
            return []

        trailing_return = frame.groupby("symbol")["close"].pct_change(periods=self.lookback)
        signals: list[SignalEvent] = []
        for row, return_value in zip(frame.itertuples(index=False), trailing_return, strict=True):
            if pd.isna(return_value):
                continue

            strength_bps = clamp_strength_bps(abs(float(return_value)) * 10_000)
            if strength_bps < self.threshold_bps:
                direction = SignalDirection.FLAT
            elif return_value > 0:
                direction = SignalDirection.LONG
            else:
                direction = SignalDirection.SHORT

            signals.append(
                SignalEvent(
                    strategy=self.metadata.name,
                    symbol=str(row.symbol),
                    timestamp_ns=int(row.timestamp_ns),
                    direction=direction,
                    strength_bps=strength_bps,
                )
            )

        return signals

