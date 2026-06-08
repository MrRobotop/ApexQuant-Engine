# Execution Engine

The execution engine simulates broker behavior, fills, slippage, commissions, partial fills, and latency.

## Supported simulation behavior

- market and limit orders
- next-bar and close-based fills
- fixed-bps or simple slippage models
- commissions
- partial fills via participation limits
- latency offsets

## Constraint

No v1 component submits real broker orders. Paper trading is simulated and uses the same internal strategy, portfolio, risk, and execution interfaces as backtesting.
