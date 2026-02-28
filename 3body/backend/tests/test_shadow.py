"""Tests for ShadowExecutionEngine."""

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.db.models import Base, ShadowTradeRecordRow
from backend.models.risk_models import Direction, OrderPlan
from backend.execution.shadow_engine import ShadowExecutionEngine


@pytest.fixture
def session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    return Session()


@pytest.fixture
def order_plan():
    return OrderPlan(
        direction=Direction.LONG,
        entry_price=50000,
        stop_price=49700,
        take_profit_price=50600,
        size_units=0.002,
        notional_usd=100,
        margin_required=10,
        fees_estimated=0.08,
        risk_reward=2.0,
        risk_per_unit=300,
        reward_per_unit=600,
    )


def test_shadow_open_close_in_db(session, order_plan):
    """Shadow engine persists trades in shadow_trade_records, no wallet."""
    engine = ShadowExecutionEngine("test_strategy", session)
    pos = engine.open_position(order_plan)

    assert pos.trade_id is not None
    assert engine.has_position()

    # Verify DB row
    row = session.query(ShadowTradeRecordRow).filter_by(trade_id=pos.trade_id).first()
    assert row is not None
    assert row.strategy_id == "test_strategy"
    assert row.close_ts is None

    # Close
    trade = engine.close_position("TP", 50600, 1700000100.0)
    assert trade.pnl_usd == pytest.approx((50600 - 50000) * 0.002, abs=0.01)
    assert not engine.has_position()


def test_shadow_pnl_calculated_correctly(session, order_plan):
    """PnL is computed on notional, same formula as real engine."""
    engine = ShadowExecutionEngine("test_strategy", session)
    engine.open_position(order_plan)

    trade = engine.close_position("TP", 50500, 1700000100.0)
    expected_pnl = (50500 - 50000) * 0.002
    assert trade.pnl_usd == pytest.approx(expected_pnl, abs=0.0001)


def test_shadow_tick_triggers_sl(session, order_plan):
    """Shadow engine monitors SL/TP on ticks."""
    engine = ShadowExecutionEngine("test_strategy", session)
    engine.open_position(order_plan)

    # Price above SL — no trigger
    result = engine.update_on_tick(49800, 1700000050.0)
    assert result is None
    assert engine.has_position()

    # Price hits SL
    result = engine.update_on_tick(49700, 1700000060.0)
    assert result == "SL"
    assert not engine.has_position()


def test_shadow_get_recent_trades(session, order_plan):
    """get_recent_trades returns closed shadow trades."""
    engine = ShadowExecutionEngine("test_strategy", session)
    engine.open_position(order_plan)
    engine.close_position("TP", 50600, 1700000100.0)

    trades = engine.get_recent_trades()
    assert len(trades) == 1
    assert trades[0].strategy_id == "test_strategy"
    assert trades[0].close_reason == "TP"
