"""Command line entrypoint for Apex Trading Engine."""

import os
import subprocess
import sys
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console

from apex_engine.backtest.runner import build_strategy, run_backtest
from apex_engine.data.generate import generate_synthetic_ohlcv
from apex_engine.data.loaders import load_ohlcv
from apex_engine.data.schemas import DataScenario
from apex_engine.data.validation import DataValidationError, validate_ohlcv_frame
from apex_engine.demo import run_demo
from apex_engine.events.schemas import OrderEvent, OrderSide, OrderType
from apex_engine.paper.engine import PaperTradingEngine
from apex_engine.portfolio import PortfolioState
from apex_engine.reporting.markdown import write_markdown_report
from apex_engine.risk import RiskEngine, load_risk_limits
from apex_engine.version import __version__

app = typer.Typer(
    name="apex",
    help="Apex Trading Engine command line interface.",
    no_args_is_help=True,
    invoke_without_command=True,
)
console = Console()
data_app = typer.Typer(help="Generate and validate local market data.")
risk_app = typer.Typer(help="Run risk checks.")
backtest_app = typer.Typer(help="Run deterministic backtests.")
report_app = typer.Typer(help="Build reports from run artifacts.")
paper_app = typer.Typer(help="Run simulated paper trading.")
dashboard_app = typer.Typer(help="Launch the Streamlit dashboard.")
app.add_typer(data_app, name="data")
app.add_typer(risk_app, name="risk")
app.add_typer(backtest_app, name="backtest")
app.add_typer(report_app, name="report")
app.add_typer(paper_app, name="paper")
app.add_typer(dashboard_app, name="dashboard")


def _version_callback(value: bool) -> None:
    if value:
        console.print(f"Apex Trading Engine {__version__}")
        raise typer.Exit()


@app.callback()
def root(
    version: Annotated[
        bool,
        typer.Option(
            "--version",
            callback=_version_callback,
            help="Show the Apex Trading Engine version.",
            is_eager=True,
        ),
    ] = False,
) -> None:
    """Run Apex Trading Engine commands."""
    _ = version


@app.command()
def demo(
    artifact_root: Annotated[
        Path,
        typer.Option("--artifact-root", help="Demo artifact root."),
    ] = Path("artifacts/runs/demo"),
    seed: Annotated[int, typer.Option("--seed", help="Deterministic demo seed.")] = 42,
    periods: Annotated[
        int,
        typer.Option("--periods", help="Synthetic daily bars per symbol."),
    ] = 120,
) -> None:
    """Run the deterministic end-to-end demo."""
    try:
        result = run_demo(artifact_root=artifact_root, seed=seed, periods=periods)
    except ValueError as error:
        console.print(f"[red]Demo failed:[/red] {error}")
        raise typer.Exit(code=1) from error

    console.print(f"Demo artifact root: {result.artifact_root}")
    for strategy_run in result.strategy_runs:
        console.print(
            f"- {strategy_run.strategy}: report={strategy_run.report_path} "
            f"final_equity={strategy_run.final_equity} "
            f"orders={strategy_run.number_of_orders} fills={strategy_run.number_of_fills}"
        )
    if result.rust_event_envelopes_loaded is not None:
        console.print(
            f"Rust event loader validated {result.rust_event_envelopes_loaded} envelopes."
        )
    console.print(f"Comparison report: {result.comparison_report_path}")


@data_app.command("generate")
def data_generate(
    scenario: Annotated[
        DataScenario,
        typer.Option("--scenario", help="Synthetic data scenario to generate."),
    ] = DataScenario.EQUITY_DAILY,
    seed: Annotated[int, typer.Option("--seed", help="Deterministic random seed.")] = 42,
    output: Annotated[
        Path,
        typer.Option("--output", help="Output directory for generated data."),
    ] = Path("data/synthetic"),
) -> None:
    """Generate deterministic synthetic OHLCV data."""
    metadata = generate_synthetic_ohlcv(scenario=scenario, seed=seed, output=output)
    console.print(f"Generated {metadata.rows} synthetic rows for {', '.join(metadata.symbols)}")
    console.print(f"CSV: {metadata.files['csv']}")
    console.print(f"Parquet: {metadata.files['parquet']}")
    console.print(f"Metadata: {metadata.files['metadata']}")


@data_app.command("validate")
def data_validate(
    input_path: Annotated[
        Path,
        typer.Option("--input", help="CSV or Parquet OHLCV file to validate."),
    ],
) -> None:
    """Validate local OHLCV data."""
    try:
        frame = load_ohlcv(input_path)
        result = validate_ohlcv_frame(frame)
    except (DataValidationError, ValueError) as error:
        console.print(f"[red]Validation failed:[/red] {error}")
        raise typer.Exit(code=1) from error

    console.print(
        f"Validation passed: {result.row_count} rows across {len(result.symbols)} symbols"
    )


@risk_app.command("check")
def risk_check(
    portfolio: Annotated[
        Path | None,
        typer.Option("--portfolio", help="Portfolio artifact to inspect when available."),
    ] = None,
    config: Annotated[
        Path,
        typer.Option("--config", help="Risk configuration YAML."),
    ] = Path("configs/risk.yaml"),
    demo: Annotated[
        bool,
        typer.Option("--demo", help="Run a deterministic demo risk check."),
    ] = False,
) -> None:
    """Run risk checks against a portfolio artifact or deterministic demo order."""
    if portfolio is not None and portfolio.exists() and not demo:
        console.print(
            "[yellow]Portfolio artifact inspection is not implemented until backtest "
            "artifacts exist. Use --demo for the phase 6 risk smoke check.[/yellow]"
        )
        raise typer.Exit(code=2)
    if portfolio is not None and not portfolio.exists() and not demo:
        console.print(
            f"[yellow]Portfolio artifact not found: {portfolio}. Running demo risk check.[/yellow]"
        )

    limits = load_risk_limits(config)
    engine = RiskEngine(limits)
    state = PortfolioState(cash=1_000_000 * 1_000_000)
    prices = {"APX": 100 * 1_000_000}
    order = OrderEvent(
        order_id="demo-order-001",
        symbol="APX",
        timestamp_ns=1,
        side=OrderSide.BUY,
        quantity=100,
        order_type=OrderType.MARKET,
        limit_price=None,
    )
    evaluation = engine.evaluate_order(order, state, prices)
    status = "accepted" if evaluation.accepted else "rejected"
    console.print(f"Risk check {status}: order_id={evaluation.check.order_id}")
    if evaluation.breaches:
        for breach in evaluation.breaches:
            console.print(
                f"- {breach.reason_code}: observed={breach.observed_value} "
                f"limit={breach.limit_value}"
            )


@backtest_app.command("run")
def backtest_run(
    strategy: Annotated[
        str,
        typer.Option("--strategy", help="Strategy name to run."),
    ],
    config: Annotated[
        Path,
        typer.Option("--config", help="Backtest configuration YAML."),
    ] = Path("configs/backtest.yaml"),
    output: Annotated[
        Path,
        typer.Option("--output", help="Output directory for run artifacts."),
    ] = Path("artifacts/runs/demo_mean_reversion"),
) -> None:
    """Run a deterministic event-driven backtest."""
    try:
        result = run_backtest(strategy_name=strategy, config_path=config, output=output)
    except ValueError as error:
        console.print(f"[red]Backtest failed:[/red] {error}")
        raise typer.Exit(code=1) from error

    console.print(f"Backtest completed: run_id={result.run_id}")
    console.print(f"Orders: {result.orders}")
    console.print(f"Fills: {result.fills}")
    console.print(f"Risk breaches: {result.risk_breaches}")
    console.print(f"Manifest: {result.artifacts.manifest_path}")


@report_app.command("build")
def report_build(
    run_id: Annotated[
        str,
        typer.Option("--run-id", help="Run ID or 'latest'."),
    ] = "latest",
    output: Annotated[
        Path,
        typer.Option("--output", help="Markdown report output path."),
    ] = Path("artifacts/reports/latest.md"),
) -> None:
    """Build a Markdown report from run artifacts."""
    try:
        report_path = write_markdown_report(run_id=run_id, output=output)
    except FileNotFoundError as error:
        console.print(f"[red]Report failed:[/red] {error}")
        raise typer.Exit(code=1) from error

    console.print(f"Report written: {report_path}")


@paper_app.command("run")
def paper_run(
    strategy: Annotated[
        str,
        typer.Option("--strategy", help="Strategy name to run in simulated paper mode."),
    ],
    config: Annotated[
        Path,
        typer.Option("--config", help="Paper trading configuration YAML."),
    ] = Path("configs/paper.yaml"),
    duration: Annotated[
        int,
        typer.Option("--duration", help="Simulated duration in seconds/bars."),
    ] = 60,
    output: Annotated[
        Path,
        typer.Option("--output", help="Output directory for paper artifacts."),
    ] = Path("artifacts/runs/paper"),
) -> None:
    """Run simulated paper trading with synthetic streaming data."""
    try:
        strategy_instance = build_strategy(strategy)
        engine = PaperTradingEngine(
            strategy=strategy_instance,
            config_path=config,
            duration_seconds=duration,
            run_id=output.name or f"paper_{strategy_instance.metadata.name}",
        )
        result = engine.run(output)
    except ValueError as error:
        console.print(f"[red]Paper run failed:[/red] {error}")
        raise typer.Exit(code=1) from error

    console.print("Simulated paper trading completed. No broker orders were submitted.")
    console.print(f"Run ID: {result.run_id}")
    console.print(f"Orders: {result.orders}")
    console.print(f"Fills: {result.fills}")
    console.print(f"Manifest: {result.artifacts.manifest_path}")


@dashboard_app.command("run")
def dashboard_run(
    artifact_root: Annotated[
        Path,
        typer.Option("--artifact-root", help="Artifact root for local runs."),
    ] = Path("artifacts/runs"),
    host: Annotated[
        str,
        typer.Option("--host", help="Streamlit host address."),
    ] = "127.0.0.1",
    port: Annotated[
        int,
        typer.Option("--port", help="Streamlit port."),
    ] = 8501,
) -> None:
    """Launch the read-only Streamlit dashboard."""
    app_path = Path("dashboard/app.py")
    if not app_path.exists():
        console.print(f"[red]Dashboard failed:[/red] missing dashboard app at {app_path}")
        raise typer.Exit(code=1)

    env = os.environ.copy()
    env["APEX_ARTIFACT_ROOT"] = str(artifact_root)
    env["STREAMLIT_SERVER_HEADLESS"] = "true"
    env["STREAMLIT_BROWSER_GATHER_USAGE_STATS"] = "false"

    command = [
        sys.executable,
        "-m",
        "streamlit",
        "run",
        str(app_path),
        "--server.address",
        host,
        "--server.port",
        str(port),
    ]
    result = subprocess.run(command, env=env, check=False)
    raise typer.Exit(code=result.returncode)


def main() -> None:
    """Console script entrypoint."""
    app()


if __name__ == "__main__":
    main()
