"""Mean reversion strategy using trailing z-scores."""

import pandas as pd

from apex_engine.events.schemas import SignalDirection, SignalEvent
from apex_engine.strategies.base import Strategy, StrategyMetadata, clamp_strength_bps


class MeanReversionStrategy(Strategy):
    """Emit contrarian signals when price deviates from a trailing mean."""

    def __init__(self, window: int = 20, entry_z: float = 1.0, exit_z: float = 0.25) -> None:
        if window < 2:
            raise ValueError("window must be at least 2")
        if entry_z <= 0:
            raise ValueError("entry_z must be positive")
        if exit_z < 0:
            raise ValueError("exit_z must be nonnegative")
        if exit_z >= entry_z:
            raise ValueError("exit_z must be less than entry_z")

        self.window = window
        self.entry_z = entry_z
        self.exit_z = exit_z
        self.metadata = StrategyMetadata(
            name="mean_reversion",
            description="Contrarian strategy based on trailing close-price z-scores.",
            parameters={"window": window, "entry_z": entry_z, "exit_z": exit_z},
            assumptions=(
                "Uses only trailing close prices.",
                "Synthetic demo signals are not performance claims.",
                "Transaction costs are applied later by the execution/backtest layers.",
            ),
            required_fields=("symbol", "timestamp_ns", "close"),
        )

    def generate_signals(self, market_data: pd.DataFrame) -> list[SignalEvent]:
        frame = self.validate_market_data(market_data)
        if frame.empty:
            return []

        grouped = frame.groupby("symbol", group_keys=False)
        rolling_mean = grouped["close"].transform(
            lambda series: series.rolling(self.window, min_periods=self.window).mean()
        )
        rolling_std = grouped["close"].transform(
            lambda series: series.rolling(self.window, min_periods=self.window).std(ddof=0)
        )
        z_score = (frame["close"] - rolling_mean) / rolling_std.replace(0, pd.NA)

        signals: list[SignalEvent] = []
        for row, z_value in zip(frame.itertuples(index=False), z_score, strict=True):
            if pd.isna(z_value):
                continue

            if z_value <= -self.entry_z:
                direction = SignalDirection.LONG
            elif z_value >= self.entry_z:
                direction = SignalDirection.SHORT
            elif abs(z_value) <= self.exit_z:
                direction = SignalDirection.FLAT
            else:
                continue

            signals.append(
                SignalEvent(
                    strategy=self.metadata.name,
                    symbol=str(row.symbol),
                    timestamp_ns=int(row.timestamp_ns),
                    direction=direction,
                    strength_bps=clamp_strength_bps(abs(float(z_value)) * 1_000),
                )
            )

        return signals

