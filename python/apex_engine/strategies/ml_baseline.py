"""Optional chronological ML baseline strategy."""

import pandas as pd

from apex_engine.events.schemas import SignalDirection, SignalEvent
from apex_engine.strategies.base import Strategy, StrategyMetadata, clamp_strength_bps


class ChronologicalMeanReturnBaseline(Strategy):
    """Simple chronological baseline that uses only prior average returns."""

    def __init__(self, min_history: int = 20, threshold_bps: int = 25) -> None:
        if min_history < 2:
            raise ValueError("min_history must be at least 2")
        if threshold_bps < 0:
            raise ValueError("threshold_bps must be nonnegative")

        self.min_history = min_history
        self.threshold_bps = threshold_bps
        self.metadata = StrategyMetadata(
            name="ml_baseline",
            description=(
                "Chronological baseline that predicts direction from expanding prior mean returns."
            ),
            parameters={"min_history": min_history, "threshold_bps": threshold_bps},
            assumptions=(
                "Uses expanding historical mean returns only.",
                "No random time-series split is used.",
                "This is a methodology placeholder, not a production ML model.",
            ),
            required_fields=("symbol", "timestamp_ns", "close"),
        )

    def generate_signals(self, market_data: pd.DataFrame) -> list[SignalEvent]:
        frame = self.validate_market_data(market_data)
        if frame.empty:
            return []

        grouped = frame.groupby("symbol", group_keys=False)
        returns = grouped["close"].pct_change()
        prior_expanding_mean = returns.groupby(frame["symbol"]).transform(
            lambda series: series.shift(1).expanding(min_periods=self.min_history).mean()
        )

        signals: list[SignalEvent] = []
        rows_and_predictions = zip(
            frame.itertuples(index=False),
            prior_expanding_mean,
            strict=True,
        )
        for row, prediction in rows_and_predictions:
            if pd.isna(prediction):
                continue

            strength_bps = clamp_strength_bps(abs(float(prediction)) * 10_000)
            if strength_bps < self.threshold_bps:
                direction = SignalDirection.FLAT
            elif prediction > 0:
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
