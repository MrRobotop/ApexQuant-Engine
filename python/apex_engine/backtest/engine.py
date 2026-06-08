"""Event-driven backtesting engine."""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path
from shutil import copyfile
from typing import Protocol

import pandas as pd

from apex_engine.backtest.config import BacktestConfig, load_raw_yaml
from apex_engine.backtest.results import BacktestArtifacts, BacktestResult
from apex_engine.data.loaders import load_ohlcv
from apex_engine.data.validation import validate_ohlcv_frame
from apex_engine.events.schemas import (
    EventKind,
    MarketDataEvent,
    OrderType,
    SignalEvent,
)
from apex_engine.execution import (
    BrokerSimulator,
    CommissionModel,
    CommissionModelType,
    FillModel,
    FillModelType,
    LatencyModel,
    MarketBar,
    OrderManagementSystem,
    SlippageModel,
    SlippageModelType,
)
from apex_engine.portfolio import (
    PortfolioState,
    apply_fill,
    mark_to_market,
    signals_to_target_events,
    targets_to_rebalance_instructions,
)
from apex_engine.risk import RiskEngine, load_risk_limits
from apex_engine.strategies import Strategy


class EventLogWriter(Protocol):
    def append(self, kind: EventKind, event: object) -> None: ...


class JsonlEventLog:
    """Small JSON-lines event writer for Python backtest artifacts."""

    def __init__(self, run_id: str) -> None:
        self.run_id = run_id
        self.sequence = 0
        self.records: list[dict] = []

    def append(self, kind: EventKind, event: object) -> None:
        self.sequence += 1
        payload = event.model_dump(mode="json") if hasattr(event, "model_dump") else asdict(event)
        self.records.append(
            {
                "schema_version": 1,
                "sequence": self.sequence,
                "event_id": f"{self.run_id}-{self.sequence:020}",
                "run_id": self.run_id,
                "timestamp_ns": payload.get("timestamp_ns", 0),
                "kind": kind.value,
                "event": payload,
            }
        )

    def write(self, path: Path) -> None:
        path.write_text(
            "".join(f"{json.dumps(record)}\n" for record in self.records),
            encoding="utf-8",
        )


def price_to_micros(price: float) -> int:
    return int(round(float(price) * 1_000_000))


def frame_with_micro_prices(frame: pd.DataFrame) -> pd.DataFrame:
    output = frame.copy()
    for column in ["open", "high", "low", "close"]:
        output[f"{column}_micros"] = output[column].map(price_to_micros)
    return output.sort_values(["timestamp_ns", "symbol"], ignore_index=True)


def build_broker(execution_config_path: Path) -> BrokerSimulator:
    raw = load_raw_yaml(execution_config_path).get("execution", {})
    fill_model = FillModel(FillModelType(raw.get("fill_model", "next_bar_open")))
    commission_model = CommissionModel(
        model_type=CommissionModelType(raw.get("commission_model", "bps")),
        fixed_amount=int(raw.get("commission_fixed", 0)),
        bps=int(float(raw.get("commission_bps", 1.0))),
    )
    slippage_model = SlippageModel(
        model_type=SlippageModelType(raw.get("slippage_model", "fixed_bps")),
        bps=int(float(raw.get("slippage_bps", 2.0))),
        volatility_multiplier=float(raw.get("volatility_multiplier", 0.0)),
    )
    latency_model = LatencyModel(latency_ms=int(raw.get("latency_ms", 0)))
    return BrokerSimulator(
        fill_model=fill_model,
        commission_model=commission_model,
        slippage_model=slippage_model,
        latency_model=latency_model,
    )


class BacktestEngine:
    """Run a deterministic event-driven backtest."""

    def __init__(self, config: BacktestConfig, strategy: Strategy, run_id: str) -> None:
        self.config = config
        self.strategy = strategy
        self.run_id = run_id

    def run(self, output_dir: Path, config_path: Path) -> BacktestResult:
        output_dir.mkdir(parents=True, exist_ok=True)

        raw_frame = load_ohlcv(self.config.data.input_path)
        validate_ohlcv_frame(raw_frame, require_synthetic_label=self.config.run.synthetic_data)
        frame = frame_with_micro_prices(raw_frame)

        state = PortfolioState(
            cash=self.config.portfolio.initial_cash,
            base_currency=self.config.portfolio.base_currency,
        )
        risk = RiskEngine(load_risk_limits(self.config.risk.config_path))
        oms = OrderManagementSystem(order_id_prefix=f"{self.run_id}-order")
        broker = build_broker(self.config.execution.config_path)
        event_log = JsonlEventLog(run_id=self.run_id)

        signals = sorted(
            self.strategy.generate_signals(frame),
            key=lambda signal: (signal.timestamp_ns, signal.symbol),
        )
        signals_by_timestamp: dict[int, list[SignalEvent]] = {}
        for signal in signals:
            signals_by_timestamp.setdefault(signal.timestamp_ns, []).append(signal)

        prices: dict[str, int] = {}
        orders: list[dict] = []
        fills: list[dict] = []
        positions: list[dict] = []
        pnl_events: list[dict] = []
        risk_events: list[dict] = []

        rows = list(frame.itertuples(index=False))
        bars_by_timestamp: dict[int, list] = {}
        for row in rows:
            bars_by_timestamp.setdefault(int(row.timestamp_ns), []).append(row)

        timestamps = sorted(bars_by_timestamp)
        next_bar_by_symbol_timestamp = self._next_bar_lookup(frame)

        for timestamp_ns in timestamps:
            for row in bars_by_timestamp[timestamp_ns]:
                prices[str(row.symbol)] = int(row.close_micros)
                event_log.append(
                    EventKind.MARKET_DATA,
                    MarketDataEvent(
                        symbol=str(row.symbol),
                        timestamp_ns=int(row.timestamp_ns),
                        open=int(row.open_micros),
                        high=int(row.high_micros),
                        low=int(row.low_micros),
                        close=int(row.close_micros),
                        volume=int(row.volume),
                        synthetic=bool(row.synthetic),
                    ),
                )

            timestamp_signals = signals_by_timestamp.get(timestamp_ns, [])
            if timestamp_signals:
                for signal in timestamp_signals:
                    event_log.append(EventKind.SIGNAL, signal)

                targets = signals_to_target_events(timestamp_signals, state, prices)
                for target in targets:
                    event_log.append(EventKind.PORTFOLIO_TARGET, target)

                instructions = targets_to_rebalance_instructions(targets, state)
                for instruction in instructions:
                    order = oms.create_order(
                        symbol=instruction.symbol,
                        side=instruction.side,
                        quantity=instruction.quantity,
                        order_type=OrderType.MARKET,
                        timestamp_ns=instruction.timestamp_ns,
                    )
                    oms.submit_order(order.order_id, timestamp_ns=instruction.timestamp_ns)
                    order_event = order.to_event()
                    event_log.append(EventKind.ORDER, order_event)

                    evaluation = risk.evaluate_order(order_event, state, prices)
                    event_log.append(EventKind.RISK_CHECK, evaluation.check)
                    for breach in evaluation.breaches:
                        risk_events.append(breach.model_dump(mode="json"))
                        event_log.append(EventKind.RISK_LIMIT_BREACH, breach)

                    oms.apply_risk_check(evaluation.check)
                    if not evaluation.accepted:
                        orders.append(order.model_dump(mode="json"))
                        continue

                    execution_row = next_bar_by_symbol_timestamp.get(
                        (instruction.symbol, instruction.timestamp_ns)
                    )
                    if execution_row is None:
                        orders.append(order.model_dump(mode="json"))
                        continue

                    fill = broker.execute_order(
                        oms,
                        order.order_id,
                        self._market_bar(execution_row),
                    )
                    if fill is not None:
                        apply_fill(state, fill)
                        fills.append(fill.model_dump(mode="json"))
                        event_log.append(EventKind.FILL, fill)
                    orders.append(order.model_dump(mode="json"))

            pnl = mark_to_market(state, prices, timestamp_ns=timestamp_ns)
            pnl_events.append(pnl.model_dump(mode="json"))
            event_log.append(EventKind.PNL, pnl)
            for symbol, position in sorted(state.positions.items()):
                current_price = prices.get(symbol)
                positions.append(
                    {
                        "timestamp_ns": timestamp_ns,
                        "symbol": symbol,
                        "quantity": position.quantity,
                        "average_price": position.average_price,
                        "realized_pnl": position.realized_pnl,
                        "market_price": current_price,
                        "market_value": position.market_value(current_price)
                        if current_price is not None
                        else 0,
                        "unrealized_pnl": position.unrealized_pnl(current_price)
                        if current_price is not None
                        else 0,
                    }
                )

        artifacts = self._write_artifacts(
            output_dir=output_dir,
            config_path=config_path,
            event_log=event_log,
            orders=orders,
            fills=fills,
            positions=positions,
            pnl_events=pnl_events,
            risk_events=risk_events,
            broker=broker,
            final_state=state,
            final_prices=prices,
        )
        return BacktestResult(
            run_id=self.run_id,
            artifacts=artifacts,
            orders=len(orders),
            fills=len(fills),
            risk_breaches=len(risk_events),
            final_equity=state.equity(prices),
        )

    def _write_artifacts(
        self,
        output_dir: Path,
        config_path: Path,
        event_log: JsonlEventLog,
        orders: list[dict],
        fills: list[dict],
        positions: list[dict],
        pnl_events: list[dict],
        risk_events: list[dict],
        broker: BrokerSimulator,
        final_state: PortfolioState,
        final_prices: dict[str, int],
    ) -> BacktestArtifacts:
        event_log_path = output_dir / "event_log.jsonl"
        orders_path = output_dir / "orders.parquet"
        fills_path = output_dir / "fills.parquet"
        positions_path = output_dir / "positions.parquet"
        pnl_path = output_dir / "pnl.parquet"
        risk_events_path = output_dir / "risk_events.parquet"
        copied_config_path = output_dir / "config.yaml"
        manifest_path = output_dir / "manifest.json"

        event_log.write(event_log_path)
        self._write_table(orders_path, orders)
        self._write_table(fills_path, fills)
        self._write_table(positions_path, positions)
        self._write_table(pnl_path, pnl_events)
        self._write_table(risk_events_path, risk_events)
        copyfile(config_path, copied_config_path)

        manifest = {
            "run_id": self.run_id,
            "status": "completed",
            "synthetic_data": self.config.run.synthetic_data,
            "strategy": self.strategy.metadata.name,
            "orders": len(orders),
            "fills": len(fills),
            "risk_breaches": len(risk_events),
            "final_equity": final_state.equity(final_prices),
            "execution_assumptions": asdict(broker.assumptions()),
            "artifacts": {
                "event_log": str(event_log_path),
                "orders": str(orders_path),
                "fills": str(fills_path),
                "positions": str(positions_path),
                "pnl": str(pnl_path),
                "risk_events": str(risk_events_path),
                "config": str(copied_config_path),
            },
        }
        manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

        return BacktestArtifacts(
            output_dir=output_dir,
            manifest_path=manifest_path,
            event_log_path=event_log_path,
            orders_path=orders_path,
            fills_path=fills_path,
            positions_path=positions_path,
            pnl_path=pnl_path,
            risk_events_path=risk_events_path,
            config_path=copied_config_path,
        )

    @staticmethod
    def _write_table(path: Path, rows: list[dict]) -> None:
        pd.DataFrame(rows).to_parquet(path, index=False)

    @staticmethod
    def _market_bar(row) -> MarketBar:
        return MarketBar(
            symbol=str(row.symbol),
            timestamp_ns=int(row.timestamp_ns),
            open=int(row.open_micros),
            high=int(row.high_micros),
            low=int(row.low_micros),
            close=int(row.close_micros),
            volume=int(row.volume),
        )

    @staticmethod
    def _next_bar_lookup(frame: pd.DataFrame) -> dict[tuple[str, int], object]:
        lookup: dict[tuple[str, int], object] = {}
        for _symbol, symbol_frame in frame.groupby("symbol"):
            rows = list(symbol_frame.sort_values("timestamp_ns").itertuples(index=False))
            for current, next_row in zip(rows, rows[1:], strict=False):
                lookup[(str(current.symbol), int(current.timestamp_ns))] = next_row
        return lookup
