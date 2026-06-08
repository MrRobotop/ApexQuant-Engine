from __future__ import annotations

from pathlib import Path

from apex_engine.demo import run_demo


def test_demo_builds_deterministic_artifacts(tmp_path: Path) -> None:
    artifact_root = tmp_path / "demo"
    result = run_demo(artifact_root=artifact_root, seed=42, periods=60)

    assert result.artifact_root == artifact_root
    assert result.comparison_report_path.exists()
    assert len(result.strategy_runs) == 2

    strategy_names = {strategy_run.strategy for strategy_run in result.strategy_runs}
    assert strategy_names == {"mean_reversion", "momentum"}

    for strategy_run in result.strategy_runs:
        assert strategy_run.run_dir.exists()
        assert strategy_run.report_path.exists()
        manifest_path = strategy_run.run_dir / "manifest.json"
        event_log_path = strategy_run.run_dir / "event_log.jsonl"
        assert manifest_path.exists()
        assert event_log_path.exists()
        assert strategy_run.number_of_orders is not None
        assert strategy_run.number_of_fills is not None

    comparison = result.comparison_report_path.read_text(encoding="utf-8")
    assert "Strategy Comparison" in comparison
    assert "mean_reversion" in comparison
    assert "momentum" in comparison
    assert "synthetic" in comparison.lower()

