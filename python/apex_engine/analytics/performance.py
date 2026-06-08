"""Performance analytics for backtest artifacts."""

import math

import pandas as pd

TRADING_DAYS_PER_YEAR = 252


def _as_float(value: int | float | None) -> float | None:
    if value is None or pd.isna(value):
        return None
    return float(value)


def compute_equity_metrics(pnl: pd.DataFrame) -> dict[str, float | int | None]:
    """Compute return, volatility, Sharpe, Sortino, drawdown, and hit rate metrics."""
    if pnl.empty or "total_equity" not in pnl.columns:
        return {
            "total_return": None,
            "annualized_return": None,
            "volatility": None,
            "sharpe": None,
            "sortino": None,
            "maximum_drawdown": None,
            "hit_rate": None,
        }

    ordered = pnl.sort_values("timestamp_ns").copy()
    equity = ordered["total_equity"].astype(float)
    initial_equity = _as_float(equity.iloc[0])
    final_equity = _as_float(equity.iloc[-1])
    if not initial_equity or initial_equity <= 0 or final_equity is None:
        total_return = None
    else:
        total_return = final_equity / initial_equity - 1.0

    returns = equity.pct_change().dropna()
    periods = len(equity)
    if total_return is None or periods <= 1:
        annualized_return = None
    else:
        annualized_return = (1.0 + total_return) ** (TRADING_DAYS_PER_YEAR / (periods - 1)) - 1.0

    volatility = (
        float(returns.std(ddof=0) * math.sqrt(TRADING_DAYS_PER_YEAR))
        if not returns.empty
        else None
    )
    mean_return = float(returns.mean()) if not returns.empty else None
    sharpe = (
        float(mean_return / returns.std(ddof=0) * math.sqrt(TRADING_DAYS_PER_YEAR))
        if mean_return is not None and returns.std(ddof=0) > 0
        else None
    )
    downside = returns[returns < 0]
    downside_std = downside.std(ddof=0)
    sortino = (
        float(mean_return / downside_std * math.sqrt(TRADING_DAYS_PER_YEAR))
        if mean_return is not None and len(downside) > 0 and downside_std > 0
        else None
    )
    drawdowns = equity / equity.cummax() - 1.0
    maximum_drawdown = float(drawdowns.min()) if not drawdowns.empty else None
    hit_rate = float((returns > 0).mean()) if not returns.empty else None

    return {
        "total_return": total_return,
        "annualized_return": annualized_return,
        "volatility": volatility,
        "sharpe": sharpe,
        "sortino": sortino,
        "maximum_drawdown": maximum_drawdown,
        "hit_rate": hit_rate,
    }


def compute_turnover(orders: pd.DataFrame, fills: pd.DataFrame, pnl: pd.DataFrame) -> float | None:
    """Compute simple notional turnover as filled notional over average equity."""
    _ = orders
    if fills.empty or pnl.empty:
        return None
    if not {"quantity", "price"}.issubset(fills.columns) or "total_equity" not in pnl.columns:
        return None

    filled_notional = (fills["quantity"].abs() * fills["price"].abs()).sum()
    average_equity = pnl["total_equity"].mean()
    if average_equity <= 0:
        return None
    return float(filled_notional / average_equity)

