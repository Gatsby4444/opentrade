"""Tests for breakout volatility strategy, compression lookback, and regime detection."""

from backend.models.market_state import (
    MarketState, TrendData, VolatilityData, MomentumData, VolumeData, StructureData,
)
from backend.strategies.breakout_volatility import BreakoutVolatilityStrategy
from backend.regime.regime_detector import RegimeDetector
from backend.regime.regime_models import MarketRegime
from backend.models.strategy_settings_models import StrategySettings


def _make_market_state(
    price=100.0,
    atr=5.0,
    compression=False,
    breakout_up=False,
    breakout_down=False,
    bb_bandwidth=None,
    atr_percentile=None,
    adx=None,
    bb_wide=None,
):
    """Create a minimal MarketState for testing."""
    return MarketState(
        symbol="BTCUSDT",
        timeframe="5m",
        timestamp=1000000,
        last_price=price,
        trend=TrendData(adx=adx, ema200_slope=0.0),
        volatility=VolatilityData(
            atr=atr,
            atr_percentile=atr_percentile,
            compression=compression,
            bb_bandwidth=bb_bandwidth or bb_wide,
            bb_upper=price + 100,
            bb_mid=price,
            bb_lower=price - 100,
        ),
        momentum=MomentumData(),
        volume=VolumeData(),
        structure=StructureData(
            highest_high_20=price + 50,
            lowest_low_20=price - 50,
            breakout_up=breakout_up,
            breakout_down=breakout_down,
        ),
    )


class TestBreakoutCompressionLookback:
    """Test that compression lookback allows signals when compression was recently true."""

    def test_no_signal_without_any_compression(self):
        bv = BreakoutVolatilityStrategy()
        ms = _make_market_state(compression=False, breakout_up=True)
        assert bv.generate(ms) is None

    def test_signal_with_current_compression_and_breakout(self):
        bv = BreakoutVolatilityStrategy()
        # Feed one compression bar first
        ms_comp = _make_market_state(compression=True, breakout_up=False)
        bv.generate(ms_comp)  # fills buffer
        # Now breakout with compression still active
        ms_breakout = _make_market_state(compression=True, breakout_up=True)
        plan = bv.generate(ms_breakout)
        assert plan is not None
        assert plan.direction.value == "LONG"

    def test_signal_with_recent_compression_lookback(self):
        """Compression was true 3 bars ago, now false, but breakout happens."""
        bv = BreakoutVolatilityStrategy()
        bv.compression_lookback = 5
        from collections import deque
        bv._compression_buffer = deque(maxlen=5)

        # Bar 1: compression true
        bv.generate(_make_market_state(compression=True, breakout_up=False))
        # Bar 2: compression false
        bv.generate(_make_market_state(compression=False, breakout_up=False))
        # Bar 3: compression false
        bv.generate(_make_market_state(compression=False, breakout_up=False))
        # Bar 4: breakout! compression is false but was true within lookback
        plan = bv.generate(_make_market_state(compression=False, breakout_up=True))
        assert plan is not None
        assert plan.direction.value == "LONG"

    def test_no_signal_when_compression_expired_from_lookback(self):
        """Compression was true >lookback bars ago — no signal."""
        bv = BreakoutVolatilityStrategy()
        bv.compression_lookback = 3
        from collections import deque
        bv._compression_buffer = deque(maxlen=3)

        # Bar 1: compression true
        bv.generate(_make_market_state(compression=True, breakout_up=False))
        # Bars 2-4: compression false (pushes true out of window)
        for _ in range(3):
            bv.generate(_make_market_state(compression=False, breakout_up=False))
        # Bar 5: breakout — but compression expired
        plan = bv.generate(_make_market_state(compression=False, breakout_up=True))
        assert plan is None

    def test_breakout_down_generates_short(self):
        bv = BreakoutVolatilityStrategy()
        bv.generate(_make_market_state(compression=True, breakout_down=False))
        plan = bv.generate(_make_market_state(compression=True, breakout_down=True))
        assert plan is not None
        assert plan.direction.value == "SHORT"

    def test_bandwidth_percentile_mode(self):
        """bandwidth_percentile mode: bw < 0.01 and atr_pct < 30."""
        bv = BreakoutVolatilityStrategy()
        bv.compression_mode = "bandwidth_percentile"
        from collections import deque
        bv._compression_buffer = deque(maxlen=5)

        # Bar with squeeze conditions
        ms_squeeze = _make_market_state(
            compression=False, breakout_up=False,
            bb_bandwidth=0.005, atr_percentile=20,
        )
        bv.generate(ms_squeeze)

        # Breakout bar (squeeze released, but still in lookback)
        ms_breakout = _make_market_state(
            compression=False, breakout_up=True,
            bb_bandwidth=0.02, atr_percentile=50,
        )
        plan = bv.generate(ms_breakout)
        assert plan is not None
        assert plan.direction.value == "LONG"


class TestBreakoutApplySettings:
    def test_apply_settings_sets_lookback(self):
        bv = BreakoutVolatilityStrategy()
        settings = StrategySettings(bv_compression_lookback=10, bv_compression_mode="bandwidth_percentile")
        bv.apply_settings(settings)
        assert bv.compression_lookback == 10
        assert bv.compression_mode == "bandwidth_percentile"
        assert bv._compression_buffer.maxlen == 10


def _detect_stable(detector, ms, n=3):
    """Call detect() n times to pass hysteresis stability window."""
    for _ in range(n):
        result = detector.detect(ms)
    return result


class TestRegimeHighVol:
    """Test that HIGH_VOL regime can actually be detected with realistic thresholds."""

    def test_high_vol_with_low_adx_high_atr_wide_bb(self):
        """ADX < 25, ATR pct > 70, BB bandwidth > 0.02 → HIGH_VOL."""
        detector = RegimeDetector()
        ms = _make_market_state(adx=20, atr_percentile=85, bb_wide=0.03)
        regime = _detect_stable(detector, ms)
        assert regime.regime == MarketRegime.HIGH_VOL

    def test_trending_takes_priority_over_high_vol(self):
        """ADX > 25 → TRENDING, even if ATR and BB are high."""
        detector = RegimeDetector()
        ms = _make_market_state(adx=30, atr_percentile=85, bb_wide=0.05)
        regime = _detect_stable(detector, ms)
        assert regime.regime == MarketRegime.TRENDING

    def test_high_vol_not_triggered_with_narrow_bb(self):
        """ATR high but BB narrow → not HIGH_VOL (falls to RANGING)."""
        detector = RegimeDetector()
        ms = _make_market_state(adx=18, atr_percentile=80, bb_wide=0.01)
        regime = _detect_stable(detector, ms)
        assert regime.regime != MarketRegime.HIGH_VOL

    def test_low_vol_detected(self):
        detector = RegimeDetector()
        ms = _make_market_state(adx=15, atr_percentile=15, bb_wide=0.01)
        regime = _detect_stable(detector, ms)
        assert regime.regime == MarketRegime.LOW_VOL

    def test_regime_distribution_all_four_possible(self):
        """Verify all 4 regimes can be produced with separate detectors."""
        regimes_seen = set()

        d1 = RegimeDetector()
        ms = _make_market_state(adx=35, atr_percentile=50, bb_wide=0.015)
        regimes_seen.add(_detect_stable(d1, ms).regime)

        d2 = RegimeDetector()
        ms = _make_market_state(adx=18, atr_percentile=85, bb_wide=0.03)
        regimes_seen.add(_detect_stable(d2, ms).regime)

        d3 = RegimeDetector()
        ms = _make_market_state(adx=18, atr_percentile=15, bb_wide=0.005)
        regimes_seen.add(_detect_stable(d3, ms).regime)

        d4 = RegimeDetector()
        ms = _make_market_state(adx=22, atr_percentile=50, bb_wide=0.015)
        regimes_seen.add(_detect_stable(d4, ms).regime)

        assert regimes_seen == {
            MarketRegime.TRENDING,
            MarketRegime.HIGH_VOL,
            MarketRegime.LOW_VOL,
            MarketRegime.RANGING,
        }

    def test_bb_wide_threshold_default_is_002(self):
        """Verify the default bb_wide_threshold is 0.02 (not 0.04)."""
        detector = RegimeDetector()
        assert detector.bb_wide_threshold == 0.02
