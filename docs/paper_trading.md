# Paper Trading

Paper trading in v1 is simulated.

## Design

- Reuses the same strategy, portfolio, risk, OMS, and execution interfaces as backtesting.
- Streams synthetic data instead of live market feeds.
- Writes the same artifact types as backtesting.

## Limitation

No real broker adapter is implemented in v1. The paper loop is a deterministic simulation only.
