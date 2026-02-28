"""Tests for 3 V2 strategies: TrendFollowing, MeanReversion, BreakoutVolatility."""

import pytest
from backend.models.market_state import (
    MarketState, TrendData, VolatilityData, MomentumData, VolumeData, StructureData,
)
from backend.strategies.trend_following import TrendFollowingStrategy
from backend.strategies.mean_reversion import MeanReversionStrategy
from backend.strategies.breakout_volatility import BreakoutVolatilityStrategy


def _make_state(**overrides):
    """Build a MarketState with full defaults, overridable."""
    defaults = dict(
        symbol="BTCUSDT", timeframe="5m", timestamp=1700000000, last_price=50000.0,
        trend=TrendData(ema9=50100, ema20=50050, ema50=49900, ema100=49800,
                        ema200=49500, sma200=49400, ema200_slope=0.001, adx=30,
                        plus_di=25, minus_di=15),
        volatility=VolatilityData(atr=200, atr_percentile=50, bb_upper=50300,
                                  bb_mid=50000, bb_lower=49700, bb_bandwidth=0.012,
                                  kc_upper=50200, kc_mid=50000, kc_lower=49800,
                                  compression=False),
        momentum=MomentumData(rsi14=50, rsi7=50, stoch_k=50, stoch_d=50,
                              macd=10, macd_signal=5, macd_hist=5, momentum=100, cci=0),
        volume=VolumeData(volume=1000, volume_ma20=900, relative_volume=1.1,
                          volume_spike=False, vwap=50000, obv=100000),
        structure=StructureData(highest_high_20=50500, lowest_low_20=49500,
                                range_size=1000, breakout_up=False, breakout_down=False,
                                dist_ema200=500, dist_vwap=0),
        trend_direction="neutral", trend_strength="moderate",
        volatility_state="normal", compression_state="none", volume_state="normal",
    )
    defaults.update(overrides)
    return MarketState(**defaults)


# =================================================================
# TrendFollowingStrategy
# =================================================================
class TestTrendFollowing:
    @pytest.fixture
    def strategy(self):
        return TrendFollowingStrategy()

    def test_long_on_bullish_pullback(self, strategy):
        """Bullish trend + price pulled back near EMA20 → LONG."""
        state = _make_state(
            last_price=50060,  # close to EMA20=50050
            trend_direction="bullish",
        )
        plan = strategy.generate(state)
        assert plan is not None
        assert plan.direction.value == "LONG"
        assert plan.stop_price < plan.entry_price
        assert plan.take_profit_price > plan.entry_price

    def test_short_on_bearish_pullback(self, strategy):
        """Bearish trend + price pulled back near EMA20 → SHORT."""
        state = _make_state(
            last_price=50040,
            trend=TrendData(adx=30, ema20=50050, ema50=50100, ema200_slope=-0.001),
            trend_direction="bearish",
        )
        plan = strategy.generate(state)
        assert plan is not None
        assert plan.direction.value == "SHORT"
        assert plan.stop_price > plan.entry_price
        assert plan.take_profit_price < plan.entry_price

    def test_none_when_no_trend(self, strategy):
        """Neutral trend → no signal."""
        state = _make_state(trend_direction="neutral")
        plan = strategy.generate(state)
        assert plan is None

    def test_none_when_adx_too_low(self, strategy):
        """ADX below threshold → no signal."""
        state = _make_state(
            trend=TrendData(adx=15, ema20=50050, ema50=49900),
            trend_direction="bullish",
            last_price=50050,
        )
        plan = strategy.generate(state)
        assert plan is None


# =================================================================
# MeanReversionStrategy
# =================================================================
class TestMeanReversion:
    @pytest.fixture
    def strategy(self):
        return MeanReversionStrategy()

    def test_long_rsi_low_bb_lower(self, strategy):
        """RSI < 35 + price at BB lower → LONG."""
        state = _make_state(
            last_price=49700,
            momentum=MomentumData(rsi14=28),
            volatility=VolatilityData(atr=200, bb_lower=49700, bb_upper=50300, bb_mid=50000),
        )
        plan = strategy.generate(state)
        assert plan is not None
        assert plan.direction.value == "LONG"
        assert plan.take_profit_price == 50000  # BB mid

    def test_short_rsi_high_bb_upper(self, strategy):
        """RSI > 65 + price at BB upper → SHORT."""
        state = _make_state(
            last_price=50300,
            momentum=MomentumData(rsi14=72),
            volatility=VolatilityData(atr=200, bb_lower=49700, bb_upper=50300, bb_mid=50000),
        )
        plan = strategy.generate(state)
        assert plan is not None
        assert plan.direction.value == "SHORT"
        assert plan.take_profit_price == 50000  # BB mid

    def test_none_when_rsi_neutral(self, strategy):
        """RSI in neutral zone → no signal."""
        state = _make_state(
            momentum=MomentumData(rsi14=50),
            volatility=VolatilityData(atr=200, bb_lower=49700, bb_upper=50300, bb_mid=50000),
        )
        plan = strategy.generate(state)
        assert plan is None


# =================================================================
# BreakoutVolatilityStrategy
# =================================================================
class TestBreakoutVolatility:
    @pytest.fixture
    def strategy(self):
        return BreakoutVolatilityStrategy()

    def test_long_compression_breakout_up(self, strategy):
        """Compression + breakout up + volume → LONG."""
        state = _make_state(
            volatility=VolatilityData(atr=200, compression=True),
            structure=StructureData(breakout_up=True, breakout_down=False),
            volume=VolumeData(relative_volume=1.5),
        )
        plan = strategy.generate(state)
        assert plan is not None
        assert plan.direction.value == "LONG"

    def test_short_compression_breakout_down(self, strategy):
        """Compression + breakout down + volume → SHORT."""
        state = _make_state(
            volatility=VolatilityData(atr=200, compression=True),
            structure=StructureData(breakout_up=False, breakout_down=True),
            volume=VolumeData(relative_volume=1.5),
        )
        plan = strategy.generate(state)
        assert plan is not None
        assert plan.direction.value == "SHORT"

    def test_none_without_compression(self, strategy):
        """No compression → no signal even with breakout."""
        state = _make_state(
            volatility=VolatilityData(atr=200, compression=False),
            structure=StructureData(breakout_up=True),
        )
        plan = strategy.generate(state)
        assert plan is None
