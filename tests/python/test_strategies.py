import pandas as pd
import pytest
from apex_engine.data.generate import generate_equity_daily_frame
from apex_engine.events.schemas import SignalDirection, SignalEvent
from apex_engine.strategies import (
    ChronologicalMeanReturnBaseline,
    MeanReversionStrategy,
    MomentumStrategy,
    PairsStrategy,
    StrategyInputError,
)


def test_mean_reversion_generates_typed_signals() -> None:
    frame = generate_equity_daily_frame(seed=42, symbols=["APX"], periods=40)
    strategy = MeanReversionStrategy(window=5, entry_z=0.5, exit_z=0.1)

    signals = strategy.generate_signals(frame)

    assert signals
    assert all(isinstance(signal, SignalEvent) for signal in signals)
    assert {signal.strategy for signal in signals} == {"mean_reversion"}
    assert {signal.direction for signal in signals}.issubset(set(SignalDirection))
    assert min(signal.timestamp_ns for signal in signals) >= int(frame["timestamp_ns"].iloc[4])


def test_momentum_generates_trailing_signals_without_future_leakage() -> None:
    frame = generate_equity_daily_frame(seed=42, symbols=["APX"], periods=40)
    strategy = MomentumStrategy(lookback=5, threshold_bps=0)

    full_signals = strategy.generate_signals(frame)
    prefix_signals = strategy.generate_signals(frame.iloc[:20])
    prefix_end = int(frame.iloc[19]["timestamp_ns"])
    full_prefix = [
        signal for signal in full_signals if signal.timestamp_ns <= prefix_end
    ]

    assert prefix_signals == full_prefix
    assert all(signal.strategy == "momentum" for signal in full_signals)


def test_pairs_strategy_emits_balanced_pair_signals() -> None:
    frame = generate_equity_daily_frame(seed=7, symbols=["APX", "BPS"], periods=60)
    strategy = PairsStrategy(symbol_a="APX", symbol_b="BPS", window=5, entry_z=0.5, exit_z=0.1)

    signals = strategy.generate_signals(frame)

    assert signals
    signal_counts = pd.Series([signal.timestamp_ns for signal in signals]).value_counts()
    assert signal_counts.isin([2]).all()
    assert {signal.symbol for signal in signals} == {"APX", "BPS"}


def test_ml_baseline_uses_chronological_history() -> None:
    frame = generate_equity_daily_frame(seed=42, symbols=["APX"], periods=50)
    strategy = ChronologicalMeanReturnBaseline(min_history=5, threshold_bps=0)

    full_signals = strategy.generate_signals(frame)
    prefix_signals = strategy.generate_signals(frame.iloc[:25])
    prefix_end = int(frame.iloc[24]["timestamp_ns"])
    full_prefix = [
        signal for signal in full_signals if signal.timestamp_ns <= prefix_end
    ]

    assert prefix_signals == full_prefix
    assert all(signal.strategy == "ml_baseline" for signal in full_signals)


def test_strategies_handle_empty_data() -> None:
    empty = pd.DataFrame(columns=["symbol", "timestamp_ns", "close"])

    assert MeanReversionStrategy().generate_signals(empty) == []
    assert MomentumStrategy().generate_signals(empty) == []
    assert PairsStrategy().generate_signals(empty) == []
    assert ChronologicalMeanReturnBaseline().generate_signals(empty) == []


def test_strategy_parameter_validation() -> None:
    with pytest.raises(ValueError, match="window"):
        MeanReversionStrategy(window=1)
    with pytest.raises(ValueError, match="lookback"):
        MomentumStrategy(lookback=0)
    with pytest.raises(ValueError, match="different"):
        PairsStrategy(symbol_a="APX", symbol_b="APX")
    with pytest.raises(ValueError, match="min_history"):
        ChronologicalMeanReturnBaseline(min_history=1)


def test_strategy_required_field_validation() -> None:
    frame = generate_equity_daily_frame(seed=42, symbols=["APX"], periods=10).drop(
        columns=["close"]
    )

    with pytest.raises(StrategyInputError, match="missing required fields: close"):
        MomentumStrategy().generate_signals(frame)


def test_pairs_strategy_requires_configured_symbols() -> None:
    frame = generate_equity_daily_frame(seed=42, symbols=["APX"], periods=10)

    with pytest.raises(StrategyInputError, match="pairs missing configured symbols: BPS"):
        PairsStrategy(symbol_a="APX", symbol_b="BPS").generate_signals(frame)


def test_strategy_metadata_documents_assumptions() -> None:
    strategies = [
        MeanReversionStrategy(),
        MomentumStrategy(),
        PairsStrategy(),
        ChronologicalMeanReturnBaseline(),
    ]

    for strategy in strategies:
        assert strategy.metadata.name
        assert strategy.metadata.description
        assert strategy.metadata.parameters
        assert strategy.metadata.assumptions
        assert strategy.metadata.required_fields
