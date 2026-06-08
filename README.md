# Apex Trading Engine

[![CI](https://github.com/MrRobotop/ApexQuant-Engine/actions/workflows/ci.yml/badge.svg)](https://github.com/MrRobotop/ApexQuant-Engine/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![Rust](https://img.shields.io/badge/Rust-stable-000000?logo=rust&logoColor=white)
![.NET](https://img.shields.io/badge/.NET-10-512BD4?logo=.net&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-supported-2496ED?logo=docker&logoColor=white)
![Synthetic Data](https://img.shields.io/badge/data-synthetic%20by%20default-2E8B57)
![License](https://img.shields.io/badge/license-MIT-lightgrey)

Apex Trading Engine is a polyglot, event-driven quantitative trading framework built for local use from a GitHub clone. The repository is designed to show how a real trading platform is assembled: typed events, deterministic research workflows, artifact-backed reporting, read-only inspection surfaces, and simulated execution without paid market data or broker credentials.

![Apex Trading Engine overview](docs/apex_overview.svg)

## Project Narrative

The codebase is structured around one central idea: strategies should produce signals, signals should become portfolio targets, risk should veto unsafe orders, and execution should remain auditable. The default path uses deterministic synthetic data so the project is usable immediately after cloning. That keeps the system honest for GitHub users, reviewers, and recruiters because every important artifact can be reproduced locally.

The implementation is intentionally split across languages where each one is strongest:

- Rust for deterministic event primitives and serialization boundaries.
- Python for data generation, strategies, backtesting, analytics, reporting, CLI, dashboard, and demo orchestration.
- .NET for typed API boundaries over saved runs.
- C++ for an optional execution benchmark module.

## Architecture

```mermaid
flowchart LR
    A[Generate synthetic OHLCV] --> B[Strategy]
    B --> C[SignalEvent]
    C --> D[PortfolioTargetEvent]
    D --> E[RiskCheckEvent]
    E --> F[OrderEvent]
    F --> G[Execution simulation]
    G --> H[FillEvent]
    H --> I[Portfolio / PnL]
    I --> J[Artifacts]
    J --> K[Report / Dashboard / API]
```

Reference docs:

- [docs/architecture.md](docs/architecture.md)
- [docs/system_design.md](docs/system_design.md)
- [docs/event_model.md](docs/event_model.md)
- [docs/risk_engine.md](docs/risk_engine.md)
- [docs/execution_engine.md](docs/execution_engine.md)
- [docs/backtesting.md](docs/backtesting.md)
- [docs/paper_trading.md](docs/paper_trading.md)
- [docs/deployment.md](docs/deployment.md)

Optional modules:

- [docs/cpp_module.md](docs/cpp_module.md)
- [docs/rust_bindings.md](docs/rust_bindings.md)

## Current Status

The repository now includes deterministic synthetic data generation, baseline strategies, portfolio accounting, pre-trade risk checks, event-driven backtesting, simulated paper trading, Markdown reports, a read-only dashboard, a .NET API, optional Rust bindings, an optional C++ benchmark module, Docker, CI, and an end-to-end demo.

## Getting Started

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip install -e .
make test
make demo
python -m apex_engine.cli --help
```

Useful commands:

```bash
apex data generate --scenario equity_daily --seed 42 --output data/synthetic
apex backtest run --strategy mean_reversion --config configs/backtest.yaml --output artifacts/runs/demo_mean_reversion
apex report build --run-id latest --output artifacts/reports/latest.md
apex dashboard run
dotnet run --project dotnet/Apex.Api
```

## Demo

```bash
make demo
```

The demo generates synthetic OHLCV data, runs mean reversion and momentum backtests, writes per-run reports, and stores everything under `artifacts/runs/demo`. The comparison report path is printed at the end of the command. A sample report is in [docs/example_report.md](docs/example_report.md).

## Dashboard

The dashboard is read-only and artifact-driven:

```bash
apex dashboard run
```

Use `--artifact-root` to point it at a different run directory. The dashboard does not recompute backtests.

## API

The .NET API serves local run artifacts:

```bash
dotnet run --project dotnet/Apex.Api
```

## Docker

```bash
docker build -t apex-trading-engine .
docker compose config
docker compose run --rm app
docker compose up api
docker compose up dashboard
```

## Contributing

Contributions should preserve the project’s core constraints:

- deterministic synthetic data by default
- no live broker claims
- no paid data dependency
- no hidden credentials
- artifact-backed reports and dashboards
- risk checks before execution

Recommended workflow:

```bash
make lint
make test
make demo
```

Keep changes small, testable, and documented. If a change affects behavior, add or update the corresponding tests and explain the limitation in the docs.

## Safety and Limitations

Apex Trading Engine is not a live trading system. Version 1 uses deterministic synthetic data and simulated execution only. It does not submit orders to brokers, require paid data, or store credentials.

Synthetic strategy results are for platform demonstration and testing. They are not evidence of live market profitability.
