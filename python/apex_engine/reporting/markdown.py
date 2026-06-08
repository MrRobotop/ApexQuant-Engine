"""Markdown report generation."""

from pathlib import Path

from apex_engine.analytics.execution import compute_execution_metrics
from apex_engine.analytics.performance import compute_equity_metrics, compute_turnover
from apex_engine.analytics.risk import compute_exposure_metrics, count_risk_breaches
from apex_engine.reporting.artifacts import load_artifact_tables, load_manifest, resolve_run_dir


def micros_to_units(value: int | float | None) -> float | None:
    if value is None:
        return None
    return float(value) / 1_000_000


def format_metric(value: float | int | None, kind: str = "number") -> str:
    if value is None:
        return "not available"
    if kind == "percent":
        return f"{float(value) * 100:.2f}%"
    if kind == "money":
        return f"{micros_to_units(value):,.2f}"
    if isinstance(value, int):
        return f"{value:,}"
    return f"{float(value):.4f}"


def build_report_markdown(run_id: str, artifact_root: Path = Path("artifacts/runs")) -> str:
    run_dir = resolve_run_dir(run_id, artifact_root=artifact_root)
    manifest = load_manifest(run_dir)
    tables = load_artifact_tables(run_dir)

    performance = compute_equity_metrics(tables["pnl"])
    execution = compute_execution_metrics(
        tables["orders"],
        tables["fills"],
        tables["risk_events"],
    )
    exposure = compute_exposure_metrics(tables["positions"], tables["pnl"])
    turnover = compute_turnover(tables["orders"], tables["fills"], tables["pnl"])
    risk_breaches = count_risk_breaches(tables["risk_events"])

    metrics = {
        **performance,
        **execution,
        **exposure,
        "turnover": turnover,
        "risk_breaches": risk_breaches,
    }

    lines = [
        f"# Apex Trading Engine Report: {manifest.get('run_id', run_dir.name)}",
        "",
        "## Run Summary",
        "",
        f"- Status: `{manifest.get('status', 'unknown')}`",
        f"- Strategy: `{manifest.get('strategy', 'unknown')}`",
        f"- Synthetic data: `{manifest.get('synthetic_data', False)}`",
        f"- Final equity: {format_metric(manifest.get('final_equity'), 'money')}",
        "",
        "## Performance Metrics",
        "",
        f"- Total return: {format_metric(metrics['total_return'], 'percent')}",
        f"- Annualized return: {format_metric(metrics['annualized_return'], 'percent')}",
        f"- Volatility: {format_metric(metrics['volatility'], 'percent')}",
        f"- Sharpe ratio: {format_metric(metrics['sharpe'])}",
        f"- Sortino ratio: {format_metric(metrics['sortino'])}",
        f"- Maximum drawdown: {format_metric(metrics['maximum_drawdown'], 'percent')}",
        f"- Hit rate: {format_metric(metrics['hit_rate'], 'percent')}",
        f"- Turnover: {format_metric(metrics['turnover'])}",
        "",
        "## Risk Metrics",
        "",
        f"- Gross exposure: {format_metric(metrics['gross_exposure'])}",
        f"- Net exposure: {format_metric(metrics['net_exposure'])}",
        f"- Risk breaches: {format_metric(metrics['risk_breaches'])}",
        "",
        "## Execution Metrics",
        "",
        f"- Transaction cost: {format_metric(metrics['transaction_cost'], 'money')}",
        f"- Slippage: {format_metric(metrics['slippage'], 'money')}",
        f"- Number of orders: {format_metric(metrics['number_of_orders'])}",
        f"- Fill rate: {format_metric(metrics['fill_rate'], 'percent')}",
        "",
        "## Execution Assumptions",
        "",
    ]
    for key, value in manifest.get("execution_assumptions", {}).items():
        lines.append(f"- {key}: `{value}`")

    lines.extend(
        [
            "",
            "## Artifacts",
            "",
        ]
    )
    for key, value in manifest.get("artifacts", {}).items():
        lines.append(f"- {key}: `{value}`")

    lines.extend(
        [
            "",
            "## Limitations",
            "",
            "- This report is generated from local backtest artifacts.",
            "- Synthetic data results are platform demonstrations, not live market performance.",
            "- No live broker integration is implemented.",
            "- Missing metrics are shown explicitly as `not available`.",
            "",
        ]
    )
    return "\n".join(lines)


def write_markdown_report(
    run_id: str,
    output: Path,
    artifact_root: Path = Path("artifacts/runs"),
) -> Path:
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(build_report_markdown(run_id, artifact_root=artifact_root), encoding="utf-8")
    return output

