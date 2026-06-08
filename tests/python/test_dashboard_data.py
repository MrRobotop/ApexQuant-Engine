from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
from apex_engine.analytics.dashboard_data import (
    build_drawdown_frame,
    compute_dashboard_summary,
    list_runs,
    load_run_bundle,
    run_table_frame,
)


def _write_dashboard_run(run_dir: Path) -> None:
    run_dir.mkdir(parents=True, exist_ok=True)
    manifest = {
        "run_id": "demo_dashboard",
        "status": "completed",
        "synthetic_data": True,
        "strategy": "mean_reversion",
        "orders": 2,
        "fills": 1,
        "risk_breaches": 1,
        "final_equity": 1_050_000_000,
        "execution_assumptions": {
            "fill_model": "next_bar_open",
            "commission_model": "bps",
            "slippage_model": "fixed_bps",
        },
        "artifacts": {
            "event_log": "event_log.jsonl",
            "orders": "orders.parquet",
            "fills": "fills.parquet",
            "positions": "positions.parquet",
            "pnl": "pnl.parquet",
            "risk_events": "risk_events.parquet",
        },
    }
    (run_dir / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

    pd.DataFrame(
        [
            {
                "order_id": "o-1",
                "symbol": "APX",
                "side": "buy",
                "quantity": 100,
                "order_type": "market",
                "timestamp_ns": 1,
                "limit_price": None,
            },
            {
                "order_id": "o-2",
                "symbol": "BPS",
                "side": "sell",
                "quantity": 50,
                "order_type": "market",
                "timestamp_ns": 2,
                "limit_price": None,
            },
        ]
    ).to_parquet(run_dir / "orders.parquet", index=False)

    pd.DataFrame(
        [
            {
                "fill_id": "f-1",
                "order_id": "o-1",
                "symbol": "APX",
                "side": "buy",
                "quantity": 100,
                "price": 10_100_000,
                "commission": 100,
                "slippage": 200,
                "timestamp_ns": 2,
            }
        ]
    ).to_parquet(run_dir / "fills.parquet", index=False)

    pd.DataFrame(
        [
            {
                "timestamp_ns": 1,
                "symbol": "APX",
                "quantity": 100,
                "average_price": 10_000_000,
                "realized_pnl": 0,
                "market_price": 10_100_000,
                "market_value": 1_010_000_000,
                "unrealized_pnl": 10_000_000,
            },
            {
                "timestamp_ns": 2,
                "symbol": "APX",
                "quantity": 100,
                "average_price": 10_000_000,
                "realized_pnl": 0,
                "market_price": 10_300_000,
                "market_value": 1_030_000_000,
                "unrealized_pnl": 30_000_000,
            },
        ]
    ).to_parquet(run_dir / "positions.parquet", index=False)

    pd.DataFrame(
        [
            {
                "timestamp_ns": 1,
                "realized_pnl": 0,
                "unrealized_pnl": 0,
                "total_equity": 1_000_000_000,
            },
            {
                "timestamp_ns": 2,
                "realized_pnl": 0,
                "unrealized_pnl": 50_000_000,
                "total_equity": 1_050_000_000,
            },
        ]
    ).to_parquet(run_dir / "pnl.parquet", index=False)

    pd.DataFrame(
        [
            {
                "timestamp_ns": 2,
                "order_id": "o-2",
                "reason_code": "max_order_notional",
                "observed_value": 999,
                "limit_value": 100,
            }
        ]
    ).to_parquet(run_dir / "risk_events.parquet", index=False)

    (run_dir / "event_log.jsonl").write_text(
        "\n".join(
            [
                json.dumps(
                    {
                        "schema_version": 1,
                        "sequence": 1,
                        "event_id": "e-1",
                        "run_id": "demo_dashboard",
                        "timestamp_ns": 1,
                        "kind": "order",
                        "event": {
                            "order_id": "o-1",
                            "symbol": "APX",
                            "timestamp_ns": 1,
                            "side": "buy",
                            "quantity": 100,
                            "order_type": "market",
                            "limit_price": None,
                        },
                    }
                ),
                json.dumps(
                    {
                        "schema_version": 1,
                        "sequence": 2,
                        "event_id": "e-2",
                        "run_id": "demo_dashboard",
                        "timestamp_ns": 2,
                        "kind": "fill",
                        "event": {
                            "fill_id": "f-1",
                            "order_id": "o-1",
                            "symbol": "APX",
                            "timestamp_ns": 2,
                            "side": "buy",
                            "quantity": 100,
                            "price": 10_100_000,
                            "commission": 100,
                            "slippage": 200,
                        },
                    }
                ),
            ]
        )
        + "\n",
        encoding="utf-8",
    )


def test_dashboard_helpers_load_artifacts(tmp_path: Path) -> None:
    artifact_root = tmp_path / "runs"
    _write_dashboard_run(artifact_root / "demo_dashboard")

    runs = list_runs(artifact_root)
    assert len(runs) == 1
    assert runs[0].run_id == "demo_dashboard"
    assert runs[0].synthetic_data is True

    bundle = load_run_bundle("demo_dashboard", artifact_root)
    summary = compute_dashboard_summary(bundle)

    assert bundle.run_id == "demo_dashboard"
    assert bundle.strategy == "mean_reversion"
    assert bundle.event_log.shape[0] == 2
    assert summary["number_of_orders"] == 2
    assert summary["number_of_fills"] == 1
    assert summary["risk_breaches"] == 1
    assert summary["fill_rate"] == 0.5
    assert summary["final_equity"] == 1_050_000_000

    drawdown = build_drawdown_frame(bundle.tables["pnl"])
    assert "drawdown" in drawdown.columns
    assert drawdown.iloc[-1]["drawdown"] == 0

    frame = run_table_frame(runs)
    assert frame.loc[0, "run_id"] == "demo_dashboard"
