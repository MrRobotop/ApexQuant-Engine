"""Local market data loaders."""

from pathlib import Path

import pandas as pd


def load_ohlcv(path: Path | str) -> pd.DataFrame:
    """Load OHLCV data from CSV or Parquet."""
    path = Path(path)
    if path.suffix.lower() == ".csv":
        return pd.read_csv(path)
    if path.suffix.lower() in {".parquet", ".pq"}:
        return pd.read_parquet(path)
    raise ValueError(f"unsupported data file extension: {path.suffix}")

