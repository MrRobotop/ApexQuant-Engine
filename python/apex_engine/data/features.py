"""Feature preparation for local OHLCV frames."""

import numpy as np
import pandas as pd


def add_basic_features(frame: pd.DataFrame, window: int = 20) -> pd.DataFrame:
    """Add trailing, non-future-looking features to an OHLCV frame."""
    if window < 2:
        raise ValueError("window must be at least 2")

    required = {"symbol", "timestamp_ns", "close"}
    missing = required.difference(frame.columns)
    if missing:
        raise ValueError(f"missing required columns for features: {', '.join(sorted(missing))}")

    output = frame.sort_values(["symbol", "timestamp_ns"]).copy()
    grouped = output.groupby("symbol", group_keys=False)

    output["return_1d"] = grouped["close"].pct_change()
    output["rolling_mean"] = grouped["close"].transform(
        lambda series: series.rolling(window=window, min_periods=window).mean()
    )
    output["rolling_volatility"] = grouped["return_1d"].transform(
        lambda series: series.rolling(window=window, min_periods=window).std(ddof=0)
    )
    rolling_std = grouped["close"].transform(
        lambda series: series.rolling(window=window, min_periods=window).std(ddof=0)
    )
    output["z_score"] = (output["close"] - output["rolling_mean"]) / rolling_std.replace(0, np.nan)
    output["momentum"] = grouped["close"].pct_change(periods=window)

    return output.sort_values(["timestamp_ns", "symbol"], ignore_index=True)

