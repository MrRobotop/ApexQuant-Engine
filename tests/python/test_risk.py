from pathlib import Path

from apex_engine.cli import app
from apex_engine.events.schemas import OrderEvent, OrderSide, OrderType
from apex_engine.portfolio import PortfolioState
from apex_engine.risk import RiskEngine, RiskLimits, RiskReasonCode, load_risk_limits
from typer.testing import CliRunner


def order(
    quantity: int = 100,
    side: OrderSide = OrderSide.BUY,
    symbol: str = "APX",
) -> OrderEvent:
    return OrderEvent(
        order_id="order-001",
        symbol=symbol,
        timestamp_ns=1,
        side=side,
        quantity=quantity,
        order_type=OrderType.MARKET,
        limit_price=None,
    )


def test_load_risk_limits_from_yaml(tmp_path: Path) -> None:
    config = tmp_path / "risk.yaml"
    config.write_text(
        """
risk:
  max_order_notional: 10
  max_position_notional: 20
  max_gross_exposure: 0.5
  max_net_exposure: 0.25
  max_leverage: 0.75
  max_daily_loss: 5
  max_drawdown: 6
  kill_switch_enabled: true
""",
        encoding="utf-8",
    )

    limits = load_risk_limits(config)

    assert limits.max_order_notional == 10_000_000
    assert limits.max_position_notional == 20_000_000
    assert limits.max_gross_exposure_bps == 5_000
    assert limits.max_net_exposure_bps == 2_500
    assert limits.max_leverage_bps == 7_500
    assert limits.max_daily_loss == 5_000_000
    assert limits.max_drawdown == 6_000_000
    assert limits.kill_switch_enabled is True


def test_risk_engine_accepts_order_within_limits() -> None:
    engine = RiskEngine(RiskLimits(max_order_notional=20_000))
    state = PortfolioState(cash=1_000_000)

    evaluation = engine.evaluate_order(order(quantity=1), state, prices={"APX": 10_000})

    assert evaluation.accepted
    assert evaluation.check.accepted is True
    assert evaluation.check.reason_code is None
    assert evaluation.breaches == ()


def test_risk_engine_rejects_max_order_notional_breach() -> None:
    engine = RiskEngine(RiskLimits(max_order_notional=9_999))
    state = PortfolioState(cash=1_000_000)

    evaluation = engine.evaluate_order(order(quantity=1), state, prices={"APX": 10_000})

    assert not evaluation.accepted
    assert evaluation.check.reason_code == RiskReasonCode.MAX_ORDER_NOTIONAL.value
    assert evaluation.breaches[0].order_id == "order-001"
    assert evaluation.breaches[0].observed_value == 10_000
    assert evaluation.breaches[0].limit_value == 9_999


def test_risk_engine_rejects_projected_position_limit() -> None:
    engine = RiskEngine(
        RiskLimits(max_order_notional=1_000_000, max_position_notional=15_000)
    )
    state = PortfolioState(cash=1_000_000)

    evaluation = engine.evaluate_order(order(quantity=2), state, prices={"APX": 10_000})

    assert not evaluation.accepted
    assert any(
        breach.reason_code == RiskReasonCode.MAX_POSITION_NOTIONAL.value
        for breach in evaluation.breaches
    )


def test_risk_engine_rejects_kill_switch() -> None:
    engine = RiskEngine(RiskLimits(kill_switch_enabled=True))
    state = PortfolioState(cash=1_000_000)

    evaluation = engine.evaluate_order(order(quantity=1), state, prices={"APX": 10_000})

    assert not evaluation.accepted
    assert evaluation.check.reason_code == RiskReasonCode.KILL_SWITCH_ENABLED.value
    assert len(evaluation.breaches) == 1


def test_risk_engine_rejects_missing_price() -> None:
    engine = RiskEngine(RiskLimits())
    state = PortfolioState(cash=1_000_000)

    evaluation = engine.evaluate_order(order(quantity=1), state, prices={})

    assert not evaluation.accepted
    assert evaluation.check.reason_code == RiskReasonCode.MISSING_PRICE.value


def test_risk_engine_rejects_invalid_quantity() -> None:
    engine = RiskEngine(RiskLimits())
    state = PortfolioState(cash=1_000_000)

    evaluation = engine.evaluate_order(order(quantity=0), state, prices={"APX": 10_000})

    assert not evaluation.accepted
    assert evaluation.check.reason_code == RiskReasonCode.INVALID_ORDER_QUANTITY.value


def test_risk_engine_rejects_exposure_and_leverage_breaches() -> None:
    engine = RiskEngine(
        RiskLimits(
            max_order_notional=1_000_000,
            max_position_notional=1_000_000,
            max_gross_exposure_bps=1_000,
            max_net_exposure_bps=1_000,
            max_leverage_bps=1_000,
        )
    )
    state = PortfolioState(cash=100_000)

    evaluation = engine.evaluate_order(order(quantity=2), state, prices={"APX": 10_000})
    reason_codes = {breach.reason_code for breach in evaluation.breaches}

    assert RiskReasonCode.MAX_GROSS_EXPOSURE.value in reason_codes
    assert RiskReasonCode.MAX_NET_EXPOSURE.value in reason_codes
    assert RiskReasonCode.MAX_LEVERAGE.value in reason_codes


def test_portfolio_loss_rules_are_auditable() -> None:
    engine = RiskEngine(RiskLimits(max_daily_loss=1_000, max_drawdown=2_000))
    state = PortfolioState(cash=100_000)

    breaches = engine.evaluate_portfolio(
        state,
        prices={},
        timestamp_ns=5,
        daily_pnl=-1_001,
        drawdown=2_001,
    )

    assert {breach.reason_code for breach in breaches} == {
        RiskReasonCode.MAX_DAILY_LOSS.value,
        RiskReasonCode.MAX_DRAWDOWN.value,
    }
    assert all(breach.order_id is None for breach in breaches)


def test_cli_risk_check_demo_accepts_default_order() -> None:
    result = CliRunner().invoke(app, ["risk", "check", "--demo"])

    assert result.exit_code == 0
    assert "Risk check accepted" in result.output


def test_cli_risk_check_missing_portfolio_falls_back_to_demo() -> None:
    result = CliRunner().invoke(app, ["risk", "check", "--portfolio", "missing.parquet"])

    assert result.exit_code == 0
    assert "Portfolio artifact not found" in result.output
    assert "Risk check accepted" in result.output

