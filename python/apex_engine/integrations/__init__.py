"""Optional cross-language integration modules."""

from apex_engine.integrations.rust_core import (
    engine_name,
    event_log_entry_count,
    is_available,
    load_event_envelopes,
    load_event_log,
    normalize_event_log_jsonl,
    roundtrip_event_envelope,
)

__all__ = [
    "engine_name",
    "event_log_entry_count",
    "is_available",
    "load_event_envelopes",
    "load_event_log",
    "normalize_event_log_jsonl",
    "roundtrip_event_envelope",
]
