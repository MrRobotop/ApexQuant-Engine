"""Artifact loading helpers for reporting."""

import json
from pathlib import Path

import pandas as pd

ARTIFACT_TABLES = {
    "orders": "orders.parquet",
    "fills": "fills.parquet",
    "positions": "positions.parquet",
    "pnl": "pnl.parquet",
    "risk_events": "risk_events.parquet",
}


def resolve_run_dir(run_id: str, artifact_root: Path = Path("artifacts/runs")) -> Path:
    """Resolve a run ID or the special latest alias to a run directory."""
    if run_id == "latest":
        candidates = [
            path
            for path in artifact_root.iterdir()
            if path.is_dir() and (path / "manifest.json").exists()
        ]
        if not candidates:
            raise FileNotFoundError(f"no completed runs found under {artifact_root}")
        return max(candidates, key=lambda path: (path / "manifest.json").stat().st_mtime)

    path = artifact_root / run_id
    if path.exists():
        return path
    direct = Path(run_id)
    if direct.exists():
        return direct
    raise FileNotFoundError(f"run not found: {run_id}")


def load_manifest(run_dir: Path) -> dict:
    manifest_path = run_dir / "manifest.json"
    return json.loads(manifest_path.read_text(encoding="utf-8"))


def load_artifact_tables(run_dir: Path) -> dict[str, pd.DataFrame]:
    tables: dict[str, pd.DataFrame] = {}
    for name, filename in ARTIFACT_TABLES.items():
        path = run_dir / filename
        tables[name] = pd.read_parquet(path) if path.exists() else pd.DataFrame()
    return tables

