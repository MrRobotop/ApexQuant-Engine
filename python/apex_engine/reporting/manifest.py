"""Run manifest helpers."""

from pathlib import Path

from apex_engine.reporting.artifacts import load_manifest, resolve_run_dir


def get_run_manifest(run_id: str, artifact_root: Path = Path("artifacts/runs")) -> dict:
    return load_manifest(resolve_run_dir(run_id, artifact_root=artifact_root))

