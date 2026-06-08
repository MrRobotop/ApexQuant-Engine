from pathlib import Path

import pandas as pd
import pytest
from apex_engine.cli import app
from apex_engine.data.features import add_basic_features
from apex_engine.data.generate import generate_equity_daily_frame, generate_synthetic_ohlcv
from apex_engine.data.loaders import load_ohlcv
from apex_engine.data.schemas import DataScenario
from apex_engine.data.validation import DataValidationError, validate_ohlcv_frame
from apex_engine.events.schemas import (
    EVENT_SCHEMA_VERSION,
    EventEnvelope,
    EventKind,
    MarketDataEvent,
)
from typer.testing import CliRunner


def test_synthetic_generation_is_deterministic() -> None:
    first = generate_equity_daily_frame(seed=42, periods=10)
    second = generate_equity_daily_frame(seed=42, periods=10)
    different = generate_equity_daily_frame(seed=43, periods=10)

    pd.testing.assert_frame_equal(first, second)
    assert not first.equals(different)
    assert first["synthetic"].all()
    assert set(first["scenario"]) == {DataScenario.EQUITY_DAILY.value}


def test_generate_writes_csv_parquet_and_metadata(tmp_path: Path) -> None:
    metadata = generate_synthetic_ohlcv(
        scenario=DataScenario.EQUITY_DAILY,
        seed=42,
        output=tmp_path,
        periods=5,
    )

    assert metadata.rows == 15
    assert Path(metadata.files["csv"]).exists()
    assert Path(metadata.files["parquet"]).exists()
    assert Path(metadata.files["metadata"]).exists()

    csv_frame = load_ohlcv(metadata.files["csv"])
    parquet_frame = load_ohlcv(metadata.files["parquet"])

    assert len(csv_frame) == 15
    assert len(parquet_frame) == 15
    validate_ohlcv_frame(csv_frame)


def test_generated_csv_is_byte_reproducible_for_fixed_seed(tmp_path: Path) -> None:
    generate_synthetic_ohlcv(
        scenario=DataScenario.EQUITY_DAILY,
        seed=42,
        output=tmp_path,
        periods=5,
    )
    first = (tmp_path / "prices.csv").read_bytes()

    generate_synthetic_ohlcv(
        scenario=DataScenario.EQUITY_DAILY,
        seed=42,
        output=tmp_path,
        periods=5,
    )
    second = (tmp_path / "prices.csv").read_bytes()

    assert first == second


def test_validation_detects_duplicate_timestamps() -> None:
    frame = generate_equity_daily_frame(seed=42, symbols=["APX"], periods=3)
    duplicate = pd.concat([frame, frame.iloc[[0]]], ignore_index=True)

    with pytest.raises(DataValidationError, match="duplicate symbol/timestamp"):
        validate_ohlcv_frame(duplicate)


def test_validation_detects_invalid_ohlc() -> None:
    frame = generate_equity_daily_frame(seed=42, symbols=["APX"], periods=3)
    frame.loc[0, "high"] = frame.loc[0, "low"] - 1

    with pytest.raises(DataValidationError, match="invalid OHLC high"):
        validate_ohlcv_frame(frame)


def test_validation_detects_missing_columns() -> None:
    frame = generate_equity_daily_frame(seed=42, symbols=["APX"], periods=3).drop(columns=["close"])

    with pytest.raises(DataValidationError, match="missing required columns: close"):
        validate_ohlcv_frame(frame)


def test_feature_creation_uses_trailing_values_only() -> None:
    frame = generate_equity_daily_frame(seed=42, symbols=["APX"], periods=6)
    features = add_basic_features(frame, window=3)

    assert {"return_1d", "rolling_mean", "rolling_volatility", "z_score", "momentum"}.issubset(
        features.columns
    )
    assert pd.isna(features.loc[0, "return_1d"])
    assert pd.isna(features.loc[1, "rolling_mean"])

    expected_mean = frame.sort_values("timestamp_ns")["close"].iloc[0:3].mean()
    actual_mean = features.sort_values("timestamp_ns")["rolling_mean"].iloc[2]
    assert actual_mean == pytest.approx(expected_mean)


def test_cli_data_generate_and_validate(tmp_path: Path) -> None:
    runner = CliRunner()
    generate_result = runner.invoke(
        app,
        [
            "data",
            "generate",
            "--scenario",
            "equity_daily",
            "--seed",
            "42",
            "--output",
            str(tmp_path),
        ],
    )

    assert generate_result.exit_code == 0
    assert (tmp_path / "prices.csv").exists()

    validate_result = runner.invoke(
        app,
        ["data", "validate", "--input", str(tmp_path / "prices.csv")],
    )

    assert validate_result.exit_code == 0
    assert "Validation passed" in validate_result.output


def test_event_envelope_schema_version_matches_rust_core() -> None:
    event = MarketDataEvent(
        symbol="APX",
        timestamp_ns=1,
        open=100_000_000,
        high=101_000_000,
        low=99_000_000,
        close=100_500_000,
        volume=1_000,
        synthetic=True,
    )
    envelope = EventEnvelope(
        sequence=1,
        event_id="run-001-00000000000000000001",
        run_id="run-001",
        timestamp_ns=1,
        kind=EventKind.MARKET_DATA,
        event=event,
    )

    assert envelope.schema_version == EVENT_SCHEMA_VERSION == 1
