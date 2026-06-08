from apex_engine.events.schemas import (
    EVENT_SCHEMA_VERSION,
    EventEnvelope,
    EventKind,
    MarketDataEvent,
)


def test_python_parses_rust_shaped_market_data_envelope() -> None:
    rust_shaped = {
        "schema_version": 1,
        "sequence": 1,
        "event_id": "run-001-00000000000000000001",
        "run_id": "run-001",
        "timestamp_ns": 1577836800000000000,
        "kind": "market_data",
        "event": {
            "type": "market_data",
            "payload": {
                "symbol": "APX",
                "timestamp_ns": 1577836800000000000,
                "open": 100_000_000,
                "high": 101_000_000,
                "low": 99_000_000,
                "close": 100_500_000,
                "volume": 1000,
                "synthetic": True,
            },
        },
    }

    envelope = EventEnvelope.model_validate(rust_shaped)

    assert envelope.schema_version == EVENT_SCHEMA_VERSION
    assert envelope.kind == EventKind.MARKET_DATA
    assert isinstance(envelope.event, MarketDataEvent)
    assert envelope.event.symbol == "APX"

