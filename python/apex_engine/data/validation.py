"""Validation for OHLCV market data artifacts."""

from dataclasses import dataclass

import pandas as pd

from apex_engine.data.schemas import REQUIRED_OHLCV_COLUMNS


@dataclass(frozen=True)
class ValidationResult:
    row_count: int
    symbols: tuple[str, ...]
    errors: tuple[str, ...] = ()

    @property
    def ok(self) -> bool:
        return not self.errors


class DataValidationError(ValueError):
    """Raised when market data validation fails."""

    def __init__(self, errors: list[str]) -> None:
        self.errors = tuple(errors)
        super().__init__("; ".join(errors))


def validate_ohlcv_frame(
    frame: pd.DataFrame,
    require_synthetic_label: bool = True,
) -> ValidationResult:
    """Validate a DataFrame containing Apex OHLCV rows."""
    errors: list[str] = []
    missing = sorted(REQUIRED_OHLCV_COLUMNS.difference(frame.columns))
    if missing:
        errors.append(f"missing required columns: {', '.join(missing)}")
        raise DataValidationError(errors)

    duplicate_mask = frame.duplicated(subset=["symbol", "timestamp_ns"], keep=False)
    if duplicate_mask.any():
        errors.append(
            "duplicate symbol/timestamp rows: "
            f"{int(duplicate_mask.sum())} duplicated records detected"
        )

    price_columns = ["open", "high", "low", "close"]
    numeric_prices = frame[price_columns].apply(pd.to_numeric, errors="coerce")
    if numeric_prices.isna().any().any():
        errors.append("price columns must be numeric")
    else:
        nonpositive_prices = (numeric_prices <= 0).any(axis=1)
        if nonpositive_prices.any():
            errors.append(f"nonpositive OHLC prices: {int(nonpositive_prices.sum())} rows")

        invalid_high = numeric_prices["high"] < numeric_prices[["open", "low", "close"]].max(axis=1)
        if invalid_high.any():
            errors.append(f"invalid OHLC high values: {int(invalid_high.sum())} rows")

        invalid_low = numeric_prices["low"] > numeric_prices[["open", "high", "close"]].min(axis=1)
        if invalid_low.any():
            errors.append(f"invalid OHLC low values: {int(invalid_low.sum())} rows")

    volume = pd.to_numeric(frame["volume"], errors="coerce")
    if volume.isna().any():
        errors.append("volume column must be numeric")
    elif (volume < 0).any():
        errors.append(f"negative volume values: {int((volume < 0).sum())} rows")

    if require_synthetic_label:
        synthetic = frame["synthetic"]
        if not synthetic.astype(bool).all():
            errors.append("all default demo rows must be labeled synthetic=true")

    symbols = tuple(sorted(frame["symbol"].astype(str).unique()))
    result = ValidationResult(row_count=len(frame), symbols=symbols, errors=tuple(errors))
    if errors:
        raise DataValidationError(errors)
    return result
