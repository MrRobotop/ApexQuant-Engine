"""Project path helpers."""

from pathlib import Path


def project_root() -> Path:
    """Return the repository root inferred from the installed source tree."""
    return Path(__file__).resolve().parents[2]


def artifact_root() -> Path:
    """Return the default local artifact directory."""
    return project_root() / "artifacts"

