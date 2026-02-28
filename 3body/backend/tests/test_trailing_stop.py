"""Tests for trailing stop & break-even manager."""

from unittest.mock import MagicMock

from backend.execution.trailing_stop import TrailingStopManager
from backend.models.risk_models import Direction


def _make_position(
    direction=Direction.LONG,
    entry_price=50000.0,
    stop_price=49500.0,
    atr_at_entry=200.0,
):
    pos = MagicMock()
    pos.direction = direction
    pos.entry_price = entry_price
    pos.stop_price = stop_price
    pos.atr_at_entry = atr_at_entry
    pos.original_stop_price = stop_price
    pos.breakeven_reached = False
    pos.trailing_active = False
    return pos


class TestTrailingStopManager:
    def test_disabled_returns_none(self):
        mgr = TrailingStopManager()
        mgr.enabled = False
        pos = _make_position()
        assert mgr.update(pos, 50300.0) is None

    def test_breakeven_trigger_long(self):
        """Profit >= breakeven_atr_trigger * ATR → SL moves to entry."""
        mgr = TrailingStopManager()
        mgr.enabled = True
        mgr.breakeven_atr_trigger = 1.0
        mgr.trailing_atr_trigger = 2.0  # higher, won't activate yet
        mgr.trailing_atr_distance = 0.5

        pos = _make_position(
            direction=Direction.LONG,
            entry_price=50000.0,
            stop_price=49500.0,
            atr_at_entry=200.0,
        )
        # Price moves to 50200 → profit = 1.0 * ATR → breakeven trigger
        new_sl = mgr.update(pos, 50200.0)
        assert new_sl is not None
        assert new_sl >= 50000.0  # at least entry price

    def test_trailing_activation_long(self):
        """Profit >= trailing_atr_trigger * ATR → trail at distance."""
        mgr = TrailingStopManager()
        mgr.enabled = True
        mgr.breakeven_atr_trigger = 0.5
        mgr.trailing_atr_trigger = 1.0
        mgr.trailing_atr_distance = 0.5

        pos = _make_position(
            direction=Direction.LONG,
            entry_price=50000.0,
            stop_price=49500.0,
            atr_at_entry=200.0,
        )
        # Price at 50300 → profit = 1.5 ATR → trailing active
        new_sl = mgr.update(pos, 50300.0)
        assert new_sl is not None
        # Trail SL = 50300 - 0.5*200 = 50200
        assert new_sl == 50200.0

    def test_no_backward_movement(self):
        """SL should never move in unfavorable direction."""
        mgr = TrailingStopManager()
        mgr.enabled = True
        mgr.breakeven_atr_trigger = 0.5
        mgr.trailing_atr_trigger = 1.0
        mgr.trailing_atr_distance = 0.5

        pos = _make_position(
            direction=Direction.LONG,
            entry_price=50000.0,
            stop_price=50200.0,  # already trailed up
            atr_at_entry=200.0,
        )
        # Price retraces to 50250 → trail SL = 50250 - 100 = 50150 < current 50200
        new_sl = mgr.update(pos, 50250.0)
        assert new_sl is None  # should not move back

    def test_short_breakeven(self):
        """SHORT: profit >= breakeven_atr_trigger → SL moves to entry."""
        mgr = TrailingStopManager()
        mgr.enabled = True
        mgr.breakeven_atr_trigger = 1.0
        mgr.trailing_atr_trigger = 2.0
        mgr.trailing_atr_distance = 0.5

        pos = _make_position(
            direction=Direction.SHORT,
            entry_price=50000.0,
            stop_price=50500.0,
            atr_at_entry=200.0,
        )
        # Price drops to 49800 → profit = 1.0 ATR
        new_sl = mgr.update(pos, 49800.0)
        assert new_sl is not None
        assert new_sl <= 50000.0  # at most entry price

    def test_short_trailing(self):
        """SHORT: trail SL downward as price falls."""
        mgr = TrailingStopManager()
        mgr.enabled = True
        mgr.breakeven_atr_trigger = 0.5
        mgr.trailing_atr_trigger = 1.0
        mgr.trailing_atr_distance = 0.5

        pos = _make_position(
            direction=Direction.SHORT,
            entry_price=50000.0,
            stop_price=50500.0,
            atr_at_entry=200.0,
        )
        # Price drops to 49700 → profit = 1.5 ATR
        new_sl = mgr.update(pos, 49700.0)
        assert new_sl is not None
        # Trail SL = 49700 + 0.5*200 = 49800
        assert new_sl == 49800.0

    def test_zero_atr_returns_none(self):
        """Zero ATR should be safe — no division errors."""
        mgr = TrailingStopManager()
        mgr.enabled = True
        pos = _make_position(atr_at_entry=0.0)
        assert mgr.update(pos, 50300.0) is None

    def test_short_breakeven_flag_set_correctly(self):
        """SHORT: breakeven_reached must be set when SL moves below entry.

        This tests the caller-side logic in execution/shadow engines,
        not the trailing_stop manager itself (which correctly uses min()).
        The bug was: caller checked `new_sl >= entry` for both LONG and SHORT.
        """
        from backend.execution.shadow_engine import ShadowExecutionEngine
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker
        from backend.db.models import Base
        from backend.models.risk_models import OrderPlan

        engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(engine)
        session = sessionmaker(bind=engine)()

        shadow = ShadowExecutionEngine("test_strat", session)
        mgr = TrailingStopManager()
        mgr.enabled = True
        mgr.breakeven_atr_trigger = 1.0
        mgr.trailing_atr_trigger = 2.0
        mgr.trailing_atr_distance = 0.5
        shadow._trailing_manager = mgr

        order = OrderPlan(
            direction=Direction.SHORT,
            entry_price=50000.0,
            stop_price=50500.0,
            take_profit_price=49000.0,
            size_units=0.01,
            notional_usd=500.0,
            margin_required=50.0,
            fees_estimated=0.4,
            risk_reward=2.0,
            risk_per_unit=500.0,
            reward_per_unit=1000.0,
            atr_at_entry=200.0,
        )
        shadow.open_position(order, timestamp=1000.0)
        # Manually set ATR (normally comes from TradePlan.atr_at_entry via strategy)
        shadow.position.atr_at_entry = 200.0

        # Price drops to 49800 → profit = 1.0 ATR → breakeven should trigger
        shadow.update_on_tick(49800.0, 1001.0)

        assert shadow.position is not None
        assert shadow.position.breakeven_reached is True
        assert shadow.position.stop_price <= 50000.0  # SL moved to entry or below
