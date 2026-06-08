"""Strategy interfaces and reference strategies."""

from apex_engine.strategies.base import Strategy, StrategyInputError, StrategyMetadata
from apex_engine.strategies.mean_reversion import MeanReversionStrategy
from apex_engine.strategies.ml_baseline import ChronologicalMeanReturnBaseline
from apex_engine.strategies.momentum import MomentumStrategy
from apex_engine.strategies.pairs import PairsStrategy

__all__ = [
    "ChronologicalMeanReturnBaseline",
    "MeanReversionStrategy",
    "MomentumStrategy",
    "PairsStrategy",
    "Strategy",
    "StrategyInputError",
    "StrategyMetadata",
]
