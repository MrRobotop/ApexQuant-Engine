from __future__ import annotations

import json
from pathlib import Path

import pytest
from apex_engine.events.schemas import EventKind
from apex_engine.integrations import rust_core


def test_rust_core_roundtrip_and_replay() -> None:
    if not rust_core.is_available():
        pytest.skip("optional apex_py extension is not installed or out of date")

    assert rust_core.engine_name() == "apex-core"

    envelope = {
        "schema_version": 1,
        "sequence": 1,
        "event_id": "demo-00000000000000000001",
        "run_id": "demo",
        "timestamp_ns": 1,
        "kind": "market_data",
        "event": {
            "type": "market_data",
            "payload": {
                "symbol": "APX",
                "timestamp_ns": 1,
                "open": 100_000_000,
                "high": 101_000_000,
                "low": 99_500_000,
                "close": 100_250_000,
                "volume": 1_000_000,
                "synthetic": True,
            },
        },
    }

    roundtripped = rust_core.roundtrip_event_envelope(envelope)
    assert roundtripped["event_id"] == envelope["event_id"]
    assert roundtripped["kind"] == envelope["kind"]

    event_log_record = {
        "schema_version": 1,
        "sequence": 1,
        "event_id": "demo-00000000000000000001",
        "run_id": "demo",
        "timestamp_ns": 1,
        "kind": "market_data",
        "event": {
            "symbol": "APX",
            "timestamp_ns": 1,
            "open": 100_000_000,
            "high": 101_000_000,
            "low": 99_500_000,
            "close": 100_250_000,
            "volume": 1_000_000,
            "synthetic": True,
        },
    }
    event_log_record_2 = {
        **event_log_record,
        "sequence": 2,
        "event_id": "demo-00000000000000000002",
    }

    event_log_text = (
        "\n".join(
            [
                json.dumps(event_log_record),
                json.dumps(event_log_record_2),
            ]
        )
        + "\n"
    )
    log_path = Path(__file__).parent / "rust_event_log.jsonl"
    log_path.write_text(event_log_text, encoding="utf-8")
    try:
        assert rust_core.event_log_entry_count(event_log_text) == 2
        normalized = rust_core.normalize_event_log_jsonl(event_log_text)
        normalized_records = [json.loads(line) for line in normalized.splitlines() if line.strip()]
        assert len(normalized_records) == 2
        assert all(record["kind"] == "market_data" for record in normalized_records)

        envelopes = rust_core.load_event_envelopes(log_path)
        assert len(envelopes) == 2
        assert envelopes[0].kind == EventKind.MARKET_DATA
        assert envelopes[0].event.symbol == "APX"
        assert envelopes[0].event.synthetic is True
    finally:
        log_path.unlink(missing_ok=True)
