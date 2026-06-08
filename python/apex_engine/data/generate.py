"""Deterministic synthetic market data generation."""

from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd

from apex_engine.data.schemas import DataScenario, SyntheticDataMetadata

DEFAULT_SYMBOLS = ["APX", "BPS", "CRX"]
DEFAULT_START = "2020-01-01"
DEFAULT_PERIODS = 252


def generate_equity_daily_frame(
    seed: int,
    symbols: list[str] | None = None,
    start: str = DEFAULT_START,
    periods: int = DEFAULT_PERIODS,
) -> pd.DataFrame:
    """Generate deterministic synthetic daily OHLCV data."""
    symbols = symbols or DEFAULT_SYMBOLS
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range(start=start, periods=periods)
    rows: list[dict[str, object]] = []

    common_shock = rng.normal(0.0002, 0.01, size=periods)

    for symbol_index, symbol in enumerate(symbols):
        idiosyncratic = rng.normal(0.0, 0.008 + symbol_index * 0.001, size=periods)
        returns = common_shock * (0.55 + symbol_index * 0.08) + idiosyncratic
        base_price = 80.0 + symbol_index * 35.0
        close_prices = base_price * np.cumprod(1.0 + returns)
        open_noise = rng.normal(0.0, 0.003, size=periods)
        open_prices = np.empty(periods)
        open_prices[0] = close_prices[0] * (1.0 + open_noise[0])
        open_prices[1:] = close_prices[:-1] * (1.0 + open_noise[1:])

        intraday_range = np.abs(rng.normal(0.006, 0.002, size=periods))
        highs = np.maximum(open_prices, close_prices) * (1.0 + intraday_range)
        lows = np.minimum(open_prices, close_prices) * (1.0 - intraday_range)
        volumes = rng.integers(100_000, 2_500_000, size=periods)

        for index, timestamp in enumerate(dates):
            rows.append(
                {
                    "symbol": symbol,
                    "timestamp": timestamp.date().isoformat(),
                    "timestamp_ns": int(timestamp.value),
                    "open": round(float(open_prices[index]), 6),
                    "high": round(float(highs[index]), 6),
                    "low": round(float(lows[index]), 6),
                    "close": round(float(close_prices[index]), 6),
                    "volume": int(volumes[index]),
                    "synthetic": True,
                    "scenario": DataScenario.EQUITY_DAILY.value,
                    "seed": seed,
                }
            )

    frame = pd.DataFrame(rows)
    return frame.sort_values(["timestamp_ns", "symbol"], ignore_index=True)


def generate_synthetic_ohlcv(
    scenario: DataScenario,
    seed: int,
    output: Path,
    symbols: list[str] | None = None,
    periods: int = DEFAULT_PERIODS,
) -> SyntheticDataMetadata:
    """Generate synthetic OHLCV files and metadata under an output directory."""
    output.mkdir(parents=True, exist_ok=True)

    if scenario != DataScenario.EQUITY_DAILY:
        raise ValueError(f"unsupported synthetic data scenario: {scenario}")

    frame = generate_equity_daily_frame(seed=seed, symbols=symbols, periods=periods)
    csv_path = output / "prices.csv"
    parquet_path = output / "prices.parquet"
    metadata_path = output / "metadata.json"

    frame.to_csv(csv_path, index=False)
    frame.to_parquet(parquet_path, index=False)

    metadata = SyntheticDataMetadata(
        scenario=scenario,
        seed=seed,
        symbols=sorted(frame["symbol"].unique().tolist()),
        rows=len(frame),
        start=pd.to_datetime(frame["timestamp"]).min().date(),
        end=pd.to_datetime(frame["timestamp"]).max().date(),
        generated_at_utc=datetime(1970, 1, 1, tzinfo=UTC),
        files={
            "csv": str(csv_path),
            "parquet": str(parquet_path),
            "metadata": str(metadata_path),
        },
    )
    metadata_path.write_text(metadata.model_dump_json(indent=2), encoding="utf-8")
    return metadata
