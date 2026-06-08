"""Optional Python wrapper for the Apex Rust core bindings."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from apex_engine.events.schemas import EventEnvelope

_REPO_ROOT = Path(__file__).resolve().parents[3]
_LOCAL_SITE_PACKAGES = [
    _REPO_ROOT / ".venv" / "lib" / "python3.14" / "site-packages",
    _REPO_ROOT / ".venv311" / "lib" / "python3.11" / "site-packages",
]

for candidate in _LOCAL_SITE_PACKAGES:
    if candidate.exists() and str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

try:
    from apex_py import (  # type: ignore[import-not-found]
        engine_name as _engine_name,
    )
    from apex_py import (
        event_log_entry_count as _event_log_entry_count,
    )
    from apex_py import (
        load_event_log_envelopes_jsonl as _load_event_log_envelopes_jsonl,
    )
    from apex_py import (
        normalize_event_log_jsonl as _normalize_event_log_jsonl,
    )
    from apex_py import (
        roundtrip_event_envelope_json as _roundtrip_event_envelope_json,
    )
    _AVAILABLE = True
except ImportError:  # pragma: no cover - optional dependency
    _AVAILABLE = False
    _engine_name = None
    _event_log_entry_count = None
    _load_event_log_envelopes_jsonl = None
    _normalize_event_log_jsonl = None
    _roundtrip_event_envelope_json = None


def is_available() -> bool:
    """Return whether the compiled Rust extension is importable."""
    return _AVAILABLE


def engine_name() -> str:
    """Return the Rust core engine name."""
    _require_available()
    return _engine_name()  # type: ignore[operator]


def roundtrip_event_envelope(payload: dict[str, Any] | str) -> dict[str, Any]:
    """Round-trip a single event envelope through Rust serialization."""
    _require_available()
    raw = payload if isinstance(payload, str) else json.dumps(payload)
    normalized = _roundtrip_event_envelope_json(raw)  # type: ignore[operator]
    return json.loads(normalized)


def normalize_event_log_jsonl(text: str) -> str:
    """Validate and normalize an event log through Rust replay primitives."""
    _require_available()
    return _normalize_event_log_jsonl(text)  # type: ignore[operator]


def event_log_entry_count(text: str) -> int:
    """Count event log entries with the Rust parser when available."""
    _require_available()
    return _event_log_entry_count(text)  # type: ignore[operator]


def load_event_envelopes(path: Path) -> list[EventEnvelope]:
    """Load typed event envelopes from a JSONL event log."""
    text = path.read_text(encoding="utf-8")
    if _AVAILABLE and _load_event_log_envelopes_jsonl is not None:
        raw_envelopes = _load_event_log_envelopes_jsonl(text)  # type: ignore[operator]
        return [EventEnvelope.model_validate(json.loads(item)) for item in raw_envelopes]

    return [
        EventEnvelope.model_validate(json.loads(line))
        for line in text.splitlines()
        if line.strip()
    ]


def load_event_log(path: Path) -> list[dict[str, Any]]:
    """Load a JSONL event log from disk as JSON-serializable event envelopes."""
    return [envelope.model_dump(mode="json") for envelope in load_event_envelopes(path)]


def _require_available() -> None:
    if not _AVAILABLE:
        raise RuntimeError(
            "The optional apex_py extension is not installed. "
            "Build it with maturin or skip Rust integration tests."
        )
