"""Tests for RiskEngine."""

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.db.models import Base, RiskSettingsRow
from backend.risk.risk_engine import RiskEngine
from backend.models.risk_models import TradePlan, RiskSettingsUpdate, Direction
from backend.models.wallet_models import WalletState


@pytest.fixture
def session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    s = Session()
    # Seed default settings
    s.add(RiskSettingsRow(
        capital_per_trade_usd=100,
        fee_rate_percent=0.04,
        slippage_percent=0.01,
        min_rr=1.5,
        max_one_position=True,
        allow_trade_if_profit_gt_fees=True,
        leverage=1.0,
    ))
    s.commit()
    return s


@pytest.fixture
def risk(session):
    return RiskEngine(session)


@pytest.fixture
def wallet_ok():
    return WalletState(
        balance_total=10000,
        balance_available=10000,
        balance_reserved=0,
        has_open_position=False,
        updated_at=0,
    )


@pytest.fixture
def wallet_broke():
    return WalletState(
        balance_total=10,
        balance_available=10,
        balance_reserved=0,
        has_open_position=False,
        updated_at=0,
    )


@pytest.fixture
def wallet_position_open():
    return WalletState(
        balance_total=10000,
        balance_available=10000,
        balance_reserved=0,
        has_open_position=True,
        updated_at=0,
    )


def test_valid_long(risk, wallet_ok):
    plan = TradePlan(
        direction=Direction.LONG,
        entry_price=50000,
        stop_price=49000,
        take_profit_price=52000,
    )
    result = risk.validate(plan, wallet_ok)
    assert result.approved
    assert result.order_plan is not None
    assert result.order_plan.direction == Direction.LONG
    assert result.order_plan.risk_reward == pytest.approx(2.0)
    assert result.order_plan.size_units > 0
    assert result.order_plan.notional_usd == 100
    assert result.order_plan.margin_required == 100  # leverage=1
    assert result.order_plan.fees_estimated > 0


def test_valid_short(risk, wallet_ok):
    plan = TradePlan(
        direction=Direction.SHORT,
        entry_price=50000,
        stop_price=51000,
        take_profit_price=48000,
    )
    result = risk.validate(plan, wallet_ok)
    assert result.approved
    assert result.order_plan.direction == Direction.SHORT
    assert result.order_plan.risk_reward == pytest.approx(2.0)


def test_rr_too_low(risk, wallet_ok):
    plan = TradePlan(
        direction=Direction.LONG,
        entry_price=50000,
        stop_price=49000,
        take_profit_price=50500,  # RR = 0.5
    )
    result = risk.validate(plan, wallet_ok)
    assert not result.approved
    assert any("R:R too low" in r for r in result.rejection_reasons)


def test_invalid_long_stops(risk, wallet_ok):
    # Stop above entry for LONG
    plan = TradePlan(
        direction=Direction.LONG,
        entry_price=50000,
        stop_price=51000,
        take_profit_price=52000,
    )
    result = risk.validate(plan, wallet_ok)
    assert not result.approved
    assert any("stop must be below entry" in r for r in result.rejection_reasons)


def test_invalid_short_stops(risk, wallet_ok):
    # Stop below entry for SHORT
    plan = TradePlan(
        direction=Direction.SHORT,
        entry_price=50000,
        stop_price=49000,
        take_profit_price=48000,
    )
    result = risk.validate(plan, wallet_ok)
    assert not result.approved
    assert any("stop must be above entry" in r for r in result.rejection_reasons)


def test_insufficient_balance(risk, wallet_broke):
    plan = TradePlan(
        direction=Direction.LONG,
        entry_price=50000,
        stop_price=49000,
        take_profit_price=52000,
    )
    result = risk.validate(plan, wallet_broke)
    assert not result.approved
    assert any("Insufficient margin" in r for r in result.rejection_reasons)


def test_position_already_open(risk, wallet_position_open):
    plan = TradePlan(
        direction=Direction.LONG,
        entry_price=50000,
        stop_price=49000,
        take_profit_price=52000,
    )
    result = risk.validate(plan, wallet_position_open)
    assert not result.approved
    assert any("open position" in r for r in result.rejection_reasons)


def test_update_settings(risk):
    new = RiskSettingsUpdate(
        capital_per_trade_usd=200,
        fee_rate_percent=0.1,
        slippage_percent=0.02,
        min_rr=2.0,
        max_one_position=False,
        allow_trade_if_profit_gt_fees=False,
    )
    updated = risk.update_settings(new)
    assert updated.capital_per_trade_usd == 200
    assert updated.min_rr == 2.0
    assert updated.max_one_position is False
