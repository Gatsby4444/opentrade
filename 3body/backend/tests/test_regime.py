"""Tests for RegimeDetector."""

import pytest
from backend.models.market_state import (
    MarketState, TrendData, VolatilityData, MomentumData, VolumeData, StructureData,
)
from backend.regime.regime_detector import RegimeDetector
from backend.regime.regime_models import MarketRegime


def _make_state(adx=None, atr_percentile=None, bb_bandwidth=None, ema200_slope=None):
    """Helper to build a MarketState with specific indicator values."""
    return MarketState(
        symbol="BTCUSDT",
        timeframe="5m",
        timestamp=1700000000,
        last_price=50000.0,
        trend=TrendData(adx=adx, ema200_slope=ema200_slope),
        volatility=VolatilityData(atr_percentile=atr_percentile, bb_bandwidth=bb_bandwidth),
    )


def _detect_stable(detector, state, n=3):
    """Call detect() n times with the same state to pass hysteresis window."""
    for _ in range(n):
        result = detector.detect(state)
    return result


@pytest.fixture
def detector():
    return RegimeDetector()


def test_trending_when_adx_high(detector):
    state = _make_state(adx=30, atr_percentile=50, bb_bandwidth=0.02)
    result = _detect_stable(detector, state)
    assert result.regime == MarketRegime.TRENDING
    assert result.confidence > 0


def test_ranging_when_adx_low(detector):
    state = _make_state(adx=15, atr_percentile=50, bb_bandwidth=0.02)
    result = _detect_stable(detector, state)
    assert result.regime == MarketRegime.RANGING


def test_high_vol_when_atr_and_bb_high(detector):
    """HIGH_VOL when ATR+BB high but ADX below trend threshold."""
    state = _make_state(adx=18, atr_percentile=85, bb_bandwidth=0.06)
    result = _detect_stable(detector, state)
    assert result.regime == MarketRegime.HIGH_VOL


def test_low_vol_when_atr_low(detector):
    state = _make_state(adx=18, atr_percentile=15, bb_bandwidth=0.01)
    result = _detect_stable(detector, state)
    assert result.regime == MarketRegime.LOW_VOL


def test_trending_priority_over_high_vol(detector):
    """TRENDING wins when ADX > 25, even if ATR+BB would qualify HIGH_VOL."""
    state = _make_state(adx=35, atr_percentile=80, bb_bandwidth=0.05)
    result = _detect_stable(detector, state)
    assert result.regime == MarketRegime.TRENDING


def test_all_none_fallback_ranging(detector):
    state = _make_state(adx=None, atr_percentile=None, bb_bandwidth=None)
    result = _detect_stable(detector, state)
    assert result.regime == MarketRegime.RANGING
    assert result.confidence == 0.3


def test_hysteresis_prevents_whipsaw(detector):
    """Regime should not switch on a single different candle."""
    trending_state = _make_state(adx=30, atr_percentile=50, bb_bandwidth=0.02)
    ranging_state = _make_state(adx=15, atr_percentile=50, bb_bandwidth=0.02)

    # Establish TRENDING
    _detect_stable(detector, trending_state)
    assert detector._confirmed_regime == MarketRegime.TRENDING

    # One RANGING candle should not switch
    result = detector.detect(ranging_state)
    assert result.regime == MarketRegime.TRENDING  # still TRENDING

    # After stability_window RANGING candles, it should switch
    _detect_stable(detector, ranging_state)
    assert detector._confirmed_regime == MarketRegime.RANGING
