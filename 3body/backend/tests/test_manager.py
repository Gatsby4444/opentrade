"""Tests for StrategyManager."""

import pytest
from backend.models.market_state import (
    MarketState, TrendData, VolatilityData, MomentumData, StructureData,
)
from backend.regime.regime_detector import RegimeDetector
from backend.regime.regime_models import MarketRegime
from backend.strategies.trend_following import TrendFollowingStrategy
from backend.strategies.mean_reversion import MeanReversionStrategy
from backend.strategies.breakout_volatility import BreakoutVolatilityStrategy
from backend.strategies.manager import StrategyManager


def _make_state(adx=30, atr_percentile=50, bb_bandwidth=0.02, **extra):
    defaults = dict(
        symbol="BTCUSDT", timeframe="5m", timestamp=1700000000, last_price=50000.0,
        trend=TrendData(adx=adx, ema20=50050, ema50=49900, ema200_slope=0.001),
        volatility=VolatilityData(atr=200, atr_percentile=atr_percentile,
                                  bb_bandwidth=bb_bandwidth, bb_upper=50300,
                                  bb_mid=50000, bb_lower=49700),
        momentum=MomentumData(rsi14=50),
        structure=StructureData(breakout_up=False, breakout_down=False),
        trend_direction="neutral",
    )
    defaults.update(extra)
    return MarketState(**defaults)


@pytest.fixture
def manager():
    strategies = [
        TrendFollowingStrategy(),
        MeanReversionStrategy(),
        BreakoutVolatilityStrategy(),
    ]
    return StrategyManager(strategies, RegimeDetector())


def _evaluate_stable(manager, state, n=3):
    """Evaluate n times to pass regime hysteresis."""
    for _ in range(n):
        result = manager.evaluate(state)
    return result


def test_trending_selects_trend_structure(manager):
    """TRENDING regime selects trend_structure_v1 (best signal quality).

    Note: trend_structure_v1 is not in this manager's strategies, but the
    regime map still points to it. active_id will be 'trend_structure_v1'.
    """
    state = _make_state(adx=30, atr_percentile=50, bb_bandwidth=0.02)
    regime, active_id, signals = _evaluate_stable(manager, state)
    assert regime.regime == MarketRegime.TRENDING
    assert active_id == "trend_structure_v1"


def test_ranging_selects_mean_reversion(manager):
    state = _make_state(adx=15, atr_percentile=50, bb_bandwidth=0.02)
    regime, active_id, signals = _evaluate_stable(manager, state)
    assert regime.regime == MarketRegime.RANGING
    assert active_id == "mean_reversion_v1"


def test_high_vol_selects_breakout(manager):
    """HIGH_VOL requires ADX below trend threshold."""
    state = _make_state(adx=18, atr_percentile=85, bb_bandwidth=0.06)
    regime, active_id, signals = _evaluate_stable(manager, state)
    assert regime.regime == MarketRegime.HIGH_VOL
    assert active_id == "breakout_vol_v1"


def test_evaluate_returns_all_signals(manager):
    state = _make_state()
    regime, active_id, signals = manager.evaluate(state)
    assert "trend_following_v1" in signals
    assert "mean_reversion_v1" in signals
    assert "breakout_vol_v1" in signals
