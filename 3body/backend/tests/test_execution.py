"""Tests for ExecutionEngine."""

import pytest
import time
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.db.models import Base, RiskSettingsRow, TradeRecordRow
from backend.models.risk_models import Direction, OrderPlan
from backend.wallet.wallet_engine import WalletEngine
from backend.execution.execution_engine import ExecutionEngine


@pytest.fixture
def session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    s = Session()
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
def wallet(session):
    w = WalletEngine(session)
    w.init_balance(10000)
    return w


@pytest.fixture
def engine(wallet, session):
    return ExecutionEngine(wallet, session)


def _make_order(direction=Direction.LONG, entry=50000, stop=49000, tp=52000,
                size=0.002, notional=100, margin=100, fees=0.08, rr=2.0):
    return OrderPlan(
        direction=direction,
        entry_price=entry,
        stop_price=stop,
        take_profit_price=tp,
        size_units=size,
        notional_usd=notional,
        margin_required=margin,
        fees_estimated=fees,
        risk_reward=rr,
        risk_per_unit=abs(entry - stop),
        reward_per_unit=abs(tp - entry),
    )


def test_open_position(engine, wallet):
    order = _make_order(margin=100)
    pos = engine.open_position(order, "test_strategy")

    assert pos is not None
    assert pos.direction == Direction.LONG
    assert pos.entry_price == 50000
    assert pos.margin_required == 100
    assert engine.has_position()

    # Wallet: margin reserved, not notional
    state = wallet.get_state()
    assert state.balance_available == pytest.approx(9900)
    assert state.balance_reserved == pytest.approx(100)
    assert state.has_open_position is True


def test_close_position_tp_long(engine, wallet):
    order = _make_order(direction=Direction.LONG, entry=50000, tp=52000, size=0.002, fees=0.08)
    engine.open_position(order, "test")

    trade = engine.close_position("TP", 52000, time.time())

    assert trade.close_reason == "TP"
    assert trade.exit_price == 52000
    # PnL = (52000 - 50000) * 0.002 = 4.0
    assert trade.pnl_usd == pytest.approx(4.0)
    assert trade.fees_usd == pytest.approx(0.08)

    assert not engine.has_position()
    state = wallet.get_state()
    assert state.has_open_position is False
    # balance_total = 10000 + 4.0 - 0.08 = 10003.92
    assert state.balance_total == pytest.approx(10003.92)


def test_close_position_sl_long(engine, wallet):
    order = _make_order(direction=Direction.LONG, entry=50000, stop=49000, size=0.002, fees=0.08)
    engine.open_position(order, "test")

    trade = engine.close_position("SL", 49000, time.time())

    assert trade.close_reason == "SL"
    # PnL = (49000 - 50000) * 0.002 = -2.0
    assert trade.pnl_usd == pytest.approx(-2.0)


def test_sl_priority_over_tp(engine):
    """SL checked first in update_on_tick for edge case."""
    order = _make_order(
        direction=Direction.LONG, entry=50000, stop=49000, tp=51000,
        size=0.002, margin=100, fees=0.08,
    )
    engine.open_position(order, "test")

    # Price hits SL
    result = engine.update_on_tick(49000, time.time())
    assert result == "SL"
    assert not engine.has_position()


def test_update_on_tick_no_position(engine):
    result = engine.update_on_tick(50000, time.time())
    assert result is None


def test_update_on_tick_no_trigger(engine):
    order = _make_order(stop=49000, tp=52000)
    engine.open_position(order, "test")

    result = engine.update_on_tick(50500, time.time())
    assert result is None
    assert engine.has_position()


def test_restore_position_on_init(session, wallet):
    # Insert an unclosed trade record manually
    row = TradeRecordRow(
        trade_id="restore-test-123",
        open_ts=time.time(),
        direction="LONG",
        entry_price=50000,
        size_units=0.002,
        notional_usd=100,
        fees_usd=0.08,
        strategy_id="test",
    )
    session.add(row)
    session.commit()

    # Create a new engine — should restore the position
    new_engine = ExecutionEngine(wallet, session)
    assert new_engine.has_position()
    assert new_engine.position.trade_id == "restore-test-123"


def test_get_recent_trades(engine):
    # Open and close two positions
    order1 = _make_order(entry=50000, margin=50, fees=0.04)
    engine.open_position(order1, "test")
    engine.close_position("TP", 52000, time.time())

    order2 = _make_order(entry=51000, stop=50000, tp=53000, margin=50, fees=0.04)
    engine.open_position(order2, "test")
    engine.close_position("SL", 50000, time.time())

    trades = engine.get_recent_trades(limit=10)
    assert len(trades) == 2
    # Most recent first
    assert trades[0].close_reason == "SL"
    assert trades[1].close_reason == "TP"
