"""Pairs strategy using a trailing spread z-score."""

import pandas as pd

from apex_engine.events.schemas import SignalDirection, SignalEvent
from apex_engine.strategies.base import (
    Strategy,
    StrategyInputError,
    StrategyMetadata,
    clamp_strength_bps,
)


class PairsStrategy(Strategy):
    """Emit paired long/short signals from a trailing price spread z-score."""

    def __init__(
        self,
        symbol_a: str = "APX",
        symbol_b: str = "BPS",
        window: int = 20,
        entry_z: float = 1.0,
        exit_z: float = 0.25,
    ) -> None:
        if symbol_a == symbol_b:
            raise ValueError("symbol_a and symbol_b must be different")
        if window < 2:
            raise ValueError("window must be at least 2")
        if entry_z <= 0:
            raise ValueError("entry_z must be positive")
        if exit_z < 0 or exit_z >= entry_z:
            raise ValueError("exit_z must be nonnegative and less than entry_z")

        self.symbol_a = symbol_a
        self.symbol_b = symbol_b
        self.window = window
        self.entry_z = entry_z
        self.exit_z = exit_z
        self.metadata = StrategyMetadata(
            name="pairs",
            description="Pairs strategy based on trailing z-score of a two-asset close spread.",
            parameters={
                "symbol_a": symbol_a,
                "symbol_b": symbol_b,
                "window": window,
                "entry_z": entry_z,
                "exit_z": exit_z,
            },
            assumptions=(
                "Uses only trailing closes from the configured pair.",
                "Uses a simple unhedged price spread in v1.",
                "Synthetic demo signals are not performance claims.",
            ),
            required_fields=("symbol", "timestamp_ns", "close"),
        )

    def generate_signals(self, market_data: pd.DataFrame) -> list[SignalEvent]:
        frame = self.validate_market_data(market_data)
        if frame.empty:
            return []

        pair_frame = frame[frame["symbol"].isin({self.symbol_a, self.symbol_b})]
        wide = pair_frame.pivot(index="timestamp_ns", columns="symbol", values="close").sort_index()
        missing_symbols = {self.symbol_a, self.symbol_b}.difference(wide.columns)
        if missing_symbols:
            raise StrategyInputError(
                f"pairs missing configured symbols: {', '.join(sorted(missing_symbols))}"
            )

        wide = wide.dropna(subset=[self.symbol_a, self.symbol_b])
        spread = wide[self.symbol_a] - wide[self.symbol_b]
        spread_mean = spread.rolling(self.window, min_periods=self.window).mean()
        spread_std = spread.rolling(self.window, min_periods=self.window).std(ddof=0)
        z_score = (spread - spread_mean) / spread_std.replace(0, pd.NA)

        signals: list[SignalEvent] = []
        for timestamp_ns, z_value in z_score.items():
            if pd.isna(z_value):
                continue

            if z_value >= self.entry_z:
                directions = {
                    self.symbol_a: SignalDirection.SHORT,
                    self.symbol_b: SignalDirection.LONG,
                }
            elif z_value <= -self.entry_z:
                directions = {
                    self.symbol_a: SignalDirection.LONG,
                    self.symbol_b: SignalDirection.SHORT,
                }
            elif abs(z_value) <= self.exit_z:
                directions = {
                    self.symbol_a: SignalDirection.FLAT,
                    self.symbol_b: SignalDirection.FLAT,
                }
            else:
                continue

            strength_bps = clamp_strength_bps(abs(float(z_value)) * 1_000)
            for symbol, direction in directions.items():
                signals.append(
                    SignalEvent(
                        strategy=self.metadata.name,
                        symbol=symbol,
                        timestamp_ns=int(timestamp_ns),
                        direction=direction,
                        strength_bps=strength_bps,
                    )
                )

        return signals

