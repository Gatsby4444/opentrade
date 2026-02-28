"""Tests for TrendStructureStrategy."""

from unittest.mock import MagicMock

from backend.strategies.trend_structure import TrendStructureStrategy
from backend.models.mtf_models import (
    MultiTimeframeContext, StructureState, SwingPoint, VolCondition,
)


def _make_market_state(price=50000.0, atr=200.0, ema20=49800.0):
    ms = MagicMock()
    ms.last_price = price
    ms.volatility.atr = atr
    ms.trend.ema20 = ema20
    return ms


def _make_mtf_context(
    bias_1h="bullish",
    bias_15m="bullish",
    bos_5m="bullish",
    swing_highs=None,
    swing_lows=None,
    atr_accel=0.1,
):
    s1h = StructureState(structure_bias=bias_1h)
    s15m = StructureState(structure_bias=bias_15m)
    s5m = StructureState(
        last_bos_direction=bos_5m,
        structure_bias=bias_1h,  # simplified
        swing_highs=swing_highs or [SwingPoint(price=49900.0, bar_index=10, timestamp=0)],
        swing_lows=swing_lows or [SwingPoint(price=49500.0, bar_index=5, timestamp=0)],
    )
    vol = VolCondition(atr_acceleration=atr_accel)
    ctx = MagicMock(spec=MultiTimeframeContext)
    ctx.structure_1h = s1h
    ctx.structure_15m = s15m
    ctx.structure_5m = s5m
    ctx.vol_condition_5m = vol
    return ctx


class TestTrendStructureStrategy:
    def test_no_mtf_returns_none(self):
        """Without MTF context, should return None."""
        strat = TrendStructureStrategy()
        ms = _make_market_state()
        assert strat.generate(ms) is None

    def test_bullish_bos_retest_generates_long(self):
        """Aligned bullish setup should generate a LONG signal."""
        strat = TrendStructureStrategy()
        # price=50000, BOS level (last SH)=49900, so price is near retest
        # price - bos_level = 100 < atr(200), so within 1 ATR
        ms = _make_market_state(price=50000.0, atr=200.0, ema20=49800.0)
        ctx = _make_mtf_context(
            bias_1h="bullish", bias_15m="bullish", bos_5m="bullish",
            swing_highs=[SwingPoint(price=49900.0, bar_index=10, timestamp=0)],
            swing_lows=[SwingPoint(price=49500.0, bar_index=5, timestamp=0)],
            atr_accel=0.1,
        )
        plan = strat.generate(ms, mtf_context=ctx)
        assert plan is not None
        assert plan.direction.value == "LONG"
        assert plan.stop_price == 49500.0  # last swing low

    def test_misaligned_htf_returns_none(self):
        """1h bearish + 5m bullish BOS → no trade."""
        strat = TrendStructureStrategy()
        ms = _make_market_state(price=50000.0, atr=200.0, ema20=49800.0)
        ctx = _make_mtf_context(
            bias_1h="bearish", bias_15m="bullish", bos_5m="bullish",
        )
        assert strat.generate(ms, mtf_context=ctx) is None

    def test_min_swing_distance_filter(self):
        """Swing range < 0.5 * ATR → rejected."""
        strat = TrendStructureStrategy()
        ms = _make_market_state(price=50000.0, atr=1000.0, ema20=49800.0)
        # swing_high=49950, swing_low=49900 → range=50, 0.5*ATR=500 → too small
        ctx = _make_mtf_context(
            swing_highs=[SwingPoint(price=49950.0, bar_index=10, timestamp=0)],
            swing_lows=[SwingPoint(price=49900.0, bar_index=5, timestamp=0)],
            atr_accel=0.1,
        )
        assert strat.generate(ms, mtf_context=ctx) is None

    def test_contraction_blocks(self):
        """ATR acceleration <= 0 → rejected (compression, not expansion)."""
        strat = TrendStructureStrategy()
        ms = _make_market_state(price=50000.0, atr=200.0, ema20=49800.0)
        ctx = _make_mtf_context(atr_accel=-0.05)
        assert strat.generate(ms, mtf_context=ctx) is None
