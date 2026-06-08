"""Execution analytics for backtest artifacts."""

import pandas as pd


def compute_execution_metrics(
    orders: pd.DataFrame,
    fills: pd.DataFrame,
    risk_events: pd.DataFrame,
) -> dict[str, float | int | None]:
    """Compute order, fill, transaction cost, slippage, and risk breach metrics."""
    number_of_orders = int(len(orders))
    number_of_fills = int(len(fills))
    fill_rate = number_of_fills / number_of_orders if number_of_orders else None

    transaction_cost = None
    slippage = None
    if not fills.empty:
        if "commission" in fills.columns:
            transaction_cost = int(fills["commission"].fillna(0).sum())
        if "slippage" in fills.columns:
            slippage = int(fills["slippage"].fillna(0).sum())

    return {
        "transaction_cost": transaction_cost,
        "slippage": slippage,
        "number_of_orders": number_of_orders,
        "number_of_fills": number_of_fills,
        "fill_rate": fill_rate,
        "risk_breaches": int(len(risk_events)),
    }

