"""Streamlit dashboard for Apex Trading Engine artifacts."""

from __future__ import annotations

import os
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st
from apex_engine.analytics.dashboard_data import (
    build_drawdown_frame,
    compute_dashboard_summary,
    list_runs,
    load_run_bundle,
    run_table_frame,
)

PAGE_NAMES = [
    "Overview",
    "Runs",
    "Equity Curve",
    "Drawdown",
    "Positions",
    "Orders and Fills",
    "Risk Breaches",
    "Execution Quality",
    "Event Stream",
    "Architecture",
]


@st.cache_data(show_spinner=False)
def cached_runs(artifact_root: str) -> list:
    return list_runs(Path(artifact_root))


@st.cache_data(show_spinner=False)
def cached_run_bundle(run_id: str, artifact_root: str):
    return load_run_bundle(run_id, Path(artifact_root))


def main() -> None:
    st.set_page_config(page_title="Apex Trading Engine", layout="wide")
    st.title("Apex Trading Engine")
    st.caption("Deterministic artifact dashboard for synthetic research and backtest runs.")

    query_root = st.query_params.get("artifact_root")
    if isinstance(query_root, list):
        query_root = query_root[0] if query_root else None
    default_root = os.environ.get("APEX_ARTIFACT_ROOT", str(Path.cwd() / "artifacts" / "runs"))
    artifact_root = Path(query_root or st.session_state.get("artifact_root") or default_root)
    if "artifact_root" not in st.session_state:
        st.session_state["artifact_root"] = str(artifact_root)

    runs = cached_runs(str(artifact_root))
    selected_run = _sidebar_controls(runs, artifact_root)
    if selected_run is None:
        st.warning("No completed runs were found under the configured artifact root.")
        st.stop()

    bundle = cached_run_bundle(selected_run, str(artifact_root))
    summary = compute_dashboard_summary(bundle)
    page = st.sidebar.radio("Page", PAGE_NAMES, index=0)

    _render_header(bundle, summary)

    page_handlers = {
        "Overview": lambda: render_overview(bundle, summary),
        "Runs": lambda: render_runs(runs),
        "Equity Curve": lambda: render_equity_curve(bundle),
        "Drawdown": lambda: render_drawdown(bundle),
        "Positions": lambda: render_positions(bundle),
        "Orders and Fills": lambda: render_orders_and_fills(bundle),
        "Risk Breaches": lambda: render_risk_breaches(bundle),
        "Execution Quality": lambda: render_execution_quality(bundle, summary),
        "Event Stream": lambda: render_event_stream(bundle),
        "Architecture": render_architecture,
    }
    page_handlers[page]()


def _sidebar_controls(runs: list, artifact_root: Path) -> str | None:
    st.sidebar.header("Run Selection")
    st.sidebar.caption(f"Artifact root: `{artifact_root}`")
    if not runs:
        return None

    labels = [f"{run.run_id} | {run.strategy or 'unknown'} | {run.status}" for run in runs]
    default_index = max(0, len(runs) - 1)
    selection = st.sidebar.selectbox("Run", labels, index=default_index)
    selected = runs[labels.index(selection)]
    return selected.run_id


def _render_header(bundle, summary: dict[str, float | int | None]) -> None:
    artifacts = bundle.manifest.get("artifacts", {})
    assumptions = bundle.manifest.get("execution_assumptions", {})
    cols = st.columns(5)
    cols[0].metric("Run", bundle.run_id)
    cols[1].metric("Final equity", _format_money(summary.get("final_equity")))
    cols[2].metric("Total return", _format_percent(summary.get("total_return")))
    cols[3].metric("Fill rate", _format_percent(summary.get("fill_rate")))
    cols[4].metric("Risk breaches", _format_int(summary.get("risk_breaches")))

    st.write(
        {
            "status": bundle.manifest.get("status", "unknown"),
            "strategy": bundle.strategy or "unknown",
            "synthetic_data": bundle.synthetic_data,
            "artifact_path": str(bundle.run_dir),
        }
    )

    with st.expander("Execution assumptions and artifacts", expanded=False):
        left, right = st.columns(2)
        with left:
            st.subheader("Assumptions")
            st.json(assumptions or {})
        with right:
            st.subheader("Artifacts")
            st.json(artifacts or {})


def render_overview(bundle, summary: dict[str, float | int | None]) -> None:
    st.subheader("Overview")
    st.caption("All views below are loaded from artifact files. No backtest is recomputed here.")

    metrics = st.columns(4)
    metrics[0].metric("Annualized return", _format_percent(summary.get("annualized_return")))
    metrics[1].metric("Volatility", _format_percent(summary.get("volatility")))
    metrics[2].metric("Sharpe", _format_number(summary.get("sharpe")))
    metrics[3].metric("Max drawdown", _format_percent(summary.get("maximum_drawdown")))

    second_row = st.columns(4)
    second_row[0].metric("Sortino", _format_number(summary.get("sortino")))
    second_row[1].metric("Turnover", _format_number(summary.get("turnover")))
    second_row[2].metric("Gross exposure", _format_number(summary.get("gross_exposure")))
    second_row[3].metric("Net exposure", _format_number(summary.get("net_exposure")))

    pnl = bundle.tables.get("pnl", pd.DataFrame())
    if not pnl.empty:
        latest_equity = float(pnl.sort_values("timestamp_ns")["total_equity"].iloc[-1])
        initial_equity = float(pnl.sort_values("timestamp_ns")["total_equity"].iloc[0])
        st.info(
            f"Equity moved from {_format_money(initial_equity)} to {_format_money(latest_equity)} "
            f"across {len(pnl)} snapshots."
        )


def render_runs(runs: list) -> None:
    st.subheader("Runs")
    st.dataframe(run_table_frame(runs), use_container_width=True, hide_index=True)


def render_equity_curve(bundle) -> None:
    st.subheader("Equity Curve")
    pnl = bundle.tables.get("pnl", pd.DataFrame())
    if pnl.empty:
        st.warning("No PnL artifact available for this run.")
        return

    frame = pnl.sort_values("timestamp_ns").copy()
    frame["timestamp"] = pd.to_datetime(frame["timestamp_ns"], unit="ns", utc=True)
    frame["equity"] = frame["total_equity"] / 1_000_000
    chart = px.line(frame, x="timestamp", y="equity", title="Equity over time")
    chart.update_layout(yaxis_title="Equity (units)", xaxis_title="Timestamp")
    st.plotly_chart(chart, use_container_width=True)
    st.dataframe(frame[["timestamp", "equity"]], use_container_width=True, hide_index=True)


def render_drawdown(bundle) -> None:
    st.subheader("Drawdown")
    pnl = bundle.tables.get("pnl", pd.DataFrame())
    frame = build_drawdown_frame(pnl)
    if frame.empty:
        st.warning("No PnL artifact available for this run.")
        return

    frame = frame.copy()
    frame["timestamp"] = pd.to_datetime(frame["timestamp_ns"], unit="ns", utc=True)
    frame["drawdown_pct"] = frame["drawdown"] * 100
    chart = px.area(frame, x="timestamp", y="drawdown_pct", title="Drawdown")
    chart.update_layout(yaxis_title="Drawdown (%)", xaxis_title="Timestamp")
    st.plotly_chart(chart, use_container_width=True)
    st.dataframe(
        frame[["timestamp", "equity", "peak", "drawdown_pct"]],
        use_container_width=True,
        hide_index=True,
    )


def render_positions(bundle) -> None:
    st.subheader("Positions")
    positions = bundle.tables.get("positions", pd.DataFrame())
    if positions.empty:
        st.warning("No position artifact available for this run.")
        return

    latest_timestamp = positions["timestamp_ns"].max()
    latest = positions[positions["timestamp_ns"] == latest_timestamp].copy()
    latest["market_value_units"] = latest["market_value"] / 1_000_000
    latest["realized_pnl_units"] = latest["realized_pnl"] / 1_000_000
    latest["unrealized_pnl_units"] = latest["unrealized_pnl"] / 1_000_000
    st.dataframe(
        latest[
            [
                "symbol",
                "quantity",
                "average_price",
                "market_price",
                "market_value_units",
                "realized_pnl_units",
                "unrealized_pnl_units",
            ]
        ],
        use_container_width=True,
        hide_index=True,
    )
    chart = px.bar(
        latest,
        x="symbol",
        y="market_value_units",
        title="Latest market value by symbol",
    )
    chart.update_layout(yaxis_title="Market value (units)", xaxis_title="Symbol")
    st.plotly_chart(chart, use_container_width=True)


def render_orders_and_fills(bundle) -> None:
    st.subheader("Orders and Fills")
    orders = bundle.tables.get("orders", pd.DataFrame())
    fills = bundle.tables.get("fills", pd.DataFrame())
    left, right = st.columns(2)
    with left:
        st.markdown("### Orders")
        st.metric("Order count", len(orders))
        st.dataframe(orders, use_container_width=True, hide_index=True)
    with right:
        st.markdown("### Fills")
        st.metric("Fill count", len(fills))
        st.dataframe(fills, use_container_width=True, hide_index=True)


def render_risk_breaches(bundle) -> None:
    st.subheader("Risk Breaches")
    risk_events = bundle.tables.get("risk_events", pd.DataFrame())
    st.metric("Risk breaches", len(risk_events))
    if risk_events.empty:
        st.info("No risk breach artifact was recorded for this run.")
        return
    st.dataframe(risk_events, use_container_width=True, hide_index=True)


def render_execution_quality(bundle, summary: dict[str, float | int | None]) -> None:
    st.subheader("Execution Quality")
    fills = bundle.tables.get("fills", pd.DataFrame())
    cols = st.columns(4)
    cols[0].metric("Fill rate", _format_percent(summary.get("fill_rate")))
    cols[1].metric("Transaction cost", _format_money(summary.get("transaction_cost")))
    cols[2].metric("Slippage", _format_money(summary.get("slippage")))
    cols[3].metric("Orders", _format_int(summary.get("number_of_orders")))

    if fills.empty:
        st.info("No fills recorded for this run.")
        return

    fill_frame = fills.copy()
    fill_frame["commission_units"] = fill_frame["commission"] / 1_000_000
    fill_frame["slippage_units"] = fill_frame["slippage"] / 1_000_000
    chart = px.scatter(
        fill_frame,
        x="quantity",
        y="price",
        color="side",
        size="commission_units",
        title="Fill prices and sizes",
    )
    chart.update_layout(xaxis_title="Quantity", yaxis_title="Price (micros)")
    st.plotly_chart(chart, use_container_width=True)
    st.dataframe(
        fill_frame[
            [
                "fill_id",
                "order_id",
                "symbol",
                "side",
                "quantity",
                "price",
                "commission_units",
                "slippage_units",
            ]
        ],
        use_container_width=True,
        hide_index=True,
    )


def render_event_stream(bundle) -> None:
    st.subheader("Event Stream")
    events = bundle.event_log.copy()
    if events.empty:
        st.warning("No event log available for this run.")
        return

    kind = st.selectbox("Event kind", ["all"] + sorted(events["kind"].dropna().unique().tolist()))
    filtered = events if kind == "all" else events[events["kind"] == kind]
    filtered = filtered.sort_values(["timestamp_ns", "sequence"], kind="stable")
    st.dataframe(filtered, use_container_width=True, hide_index=True)


def render_architecture() -> None:
    st.subheader("Architecture")
    st.markdown(
        """
        ```text
        MarketDataEvent
          -> Strategy
          -> SignalEvent
          -> PortfolioTargetEvent
          -> RiskCheckEvent
          -> OrderEvent
          -> ExecutionEvent
          -> FillEvent
          -> PortfolioUpdateEvent
          -> PnLEvent
          -> ReportArtifact
        ```

        Apex is intentionally split across Python for research and artifact orchestration,
        Rust for deterministic event primitives, .NET for the local API boundary, and C++
        only where it adds optional simulation value.

        The dashboard is a read-only surface over generated artifacts.
        """
    )


def _format_money(value: float | int | None) -> str:
    if value is None:
        return "n/a"
    return f"{float(value) / 1_000_000:,.2f}"


def _format_percent(value: float | int | None) -> str:
    if value is None:
        return "n/a"
    return f"{float(value) * 100:,.2f}%"


def _format_number(value: float | int | None) -> str:
    if value is None:
        return "n/a"
    return f"{float(value):,.4f}"


def _format_int(value: float | int | None) -> str:
    if value is None:
        return "n/a"
    return f"{int(value):,}"


if __name__ == "__main__":
    main()
