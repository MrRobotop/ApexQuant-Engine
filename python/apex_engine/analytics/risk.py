"""Risk analytics for backtest artifacts."""

import pandas as pd


def compute_exposure_metrics(positions: pd.DataFrame, pnl: pd.DataFrame) -> dict[str, float | None]:
    """Compute gross and net exposure ratios from position snapshots."""
    if positions.empty or pnl.empty:
        return {"gross_exposure": None, "net_exposure": None}
    required = {"timestamp_ns", "market_value"}
    if not required.issubset(positions.columns) or "total_equity" not in pnl.columns:
        return {"gross_exposure": None, "net_exposure": None}

    exposures = positions.groupby("timestamp_ns")["market_value"].agg(
        gross=lambda values: values.abs().sum(),
        net="sum",
    )
    equity = pnl.set_index("timestamp_ns")["total_equity"]
    joined = exposures.join(equity, how="inner")
    joined = joined[joined["total_equity"] > 0]
    if joined.empty:
        return {"gross_exposure": None, "net_exposure": None}

    return {
        "gross_exposure": float((joined["gross"] / joined["total_equity"]).max()),
        "net_exposure": float((joined["net"].abs() / joined["total_equity"]).max()),
    }


def count_risk_breaches(risk_events: pd.DataFrame) -> int:
    return int(len(risk_events))

