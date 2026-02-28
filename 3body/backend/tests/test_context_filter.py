"""Tests for context filter."""

from unittest.mock import MagicMock

from backend.filters.context_filter import ContextFilter
from backend.models.filter_models import FilterResult
from backend.models.risk_models import Direction, TradePlan
from backend.models.mtf_models import (
    MultiTimeframeContext, StructureState, VolCondition,
)


def _make_trade_plan(direction=Direction.LONG):
    return TradePlan(
        direction=direction,
        entry_price=50000.0,
        stop_price=49500.0,
        take_profit_price=51000.0,
        timeframe="5m",
        strategy_id="test",
    )


def _make_market_state(price=50000.0, trend_strength="moderate"):
    ms = MagicMock()
    ms.last_price = price
    ms.trend_strength = trend_strength
    ms.volatility.bb_upper = None
    ms.volatility.bb_lower = None
    return ms


def _make_mtf_context(bias_1h="neutral", vol_phase="normal", bb_upper=None, bb_lower=None):
    s1h = StructureState(structure_bias=bias_1h)
    vol = VolCondition(phase=vol_phase)
    ms_1h = MagicMock()
    ms_1h.volatility.bb_upper = bb_upper
    ms_1h.volatility.bb_lower = bb_lower

    ctx = MagicMock(spec=MultiTimeframeContext)
    ctx.structure_1h = s1h
    ctx.vol_condition_5m = vol
    ctx.tf_1h = ms_1h if bb_upper is not None else None
    return ctx


class TestContextFilter:
    def test_passes_when_disabled(self):
        cf = ContextFilter()
        cf.enabled = False
        plan = _make_trade_plan()
        ms = _make_market_state()
        result = cf.evaluate(plan, None, ms)
        assert result.passed is True

    def test_htf_bearish_blocks_long(self):
        cf = ContextFilter()
        cf.enabled = True
        plan = _make_trade_plan(Direction.LONG)
        ms = _make_market_state()
        ctx = _make_mtf_context(bias_1h="bearish")
        result = cf.evaluate(plan, ctx, ms)
        assert result.passed is False
        assert "HTF_BEARISH_BLOCKS_LONG" in result.reasons

    def test_htf_bullish_blocks_short(self):
        cf = ContextFilter()
        cf.enabled = True
        plan = _make_trade_plan(Direction.SHORT)
        ms = _make_market_state()
        ctx = _make_mtf_context(bias_1h="bullish")
        result = cf.evaluate(plan, ctx, ms)
        assert result.passed is False
        assert "HTF_BULLISH_BLOCKS_SHORT" in result.reasons

    def test_low_vol_weak_trend_blocks(self):
        cf = ContextFilter()
        cf.enabled = True
        plan = _make_trade_plan()
        ms = _make_market_state(trend_strength="weak")
        ctx = _make_mtf_context(vol_phase="contraction")
        result = cf.evaluate(plan, ctx, ms)
        assert result.passed is False
        assert "LOW_VOL_WEAK_TREND" in result.reasons

    def test_passes_all_checks(self):
        cf = ContextFilter()
        cf.enabled = True
        plan = _make_trade_plan(Direction.LONG)
        ms = _make_market_state(price=51000.0, trend_strength="strong")
        ctx = _make_mtf_context(
            bias_1h="bullish", vol_phase="normal",
            bb_upper=52000.0, bb_lower=48000.0,
        )
        result = cf.evaluate(plan, ctx, ms)
        assert result.passed is True

    def test_range_filter_blocks_mid_range(self):
        cf = ContextFilter()
        cf.enabled = True
        # Price at 50000, BB range 48000-52000, mid range is 49200-50800
        plan = _make_trade_plan(Direction.LONG)
        ms = _make_market_state(price=50000.0, trend_strength="strong")
        ctx = _make_mtf_context(
            bias_1h="bullish", vol_phase="normal",
            bb_upper=52000.0, bb_lower=48000.0,
        )
        result = cf.evaluate(plan, ctx, ms)
        assert result.passed is False
        assert "PRICE_IN_1H_MID_RANGE" in result.reasons
