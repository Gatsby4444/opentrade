"""Tests for market structure detection engine."""

import pandas as pd

from backend.structure.structure_engine import detect_structure


def _make_df(highs, lows, closes=None, base_ts=1000000):
    """Create a minimal OHLCV DataFrame from high/low arrays."""
    n = len(highs)
    if closes is None:
        closes = [(h + l) / 2 for h, l in zip(highs, lows)]
    opens = closes  # simplified
    return pd.DataFrame({
        "timestamp": [base_ts + i * 300_000 for i in range(n)],
        "open": opens,
        "high": highs,
        "low": lows,
        "close": closes,
        "volume": [100.0] * n,
    })


class TestSwingDetection:
    def test_detects_swing_high(self):
        """A clear peak in the middle should be detected as swing high."""
        highs = [10, 11, 12, 15, 12, 11, 10, 9, 8, 9, 10, 11, 10]
        lows = [9, 10, 11, 14, 11, 10, 9, 8, 7, 8, 9, 10, 9]
        df = _make_df(highs, lows)
        result = detect_structure(df, lookback=3)
        assert len(result.swing_highs) >= 1
        assert result.swing_highs[0].price == 15.0

    def test_detects_swing_low(self):
        """A clear trough should be detected as swing low."""
        highs = [15, 14, 13, 10, 13, 14, 15, 16, 17, 16, 15, 14, 13]
        lows = [14, 13, 12, 8, 12, 13, 14, 15, 16, 15, 14, 13, 12]
        df = _make_df(highs, lows)
        result = detect_structure(df, lookback=3)
        assert len(result.swing_lows) >= 1
        assert result.swing_lows[0].price == 8.0

    def test_insufficient_bars_returns_empty(self):
        """Not enough bars for lookback → empty structure."""
        highs = [100.0] * 5
        lows = [99.0] * 5
        df = _make_df(highs, lows)
        result = detect_structure(df, lookback=5)
        assert result.structure_bias == "neutral"
        assert len(result.swing_highs) == 0


class TestStructureBias:
    def test_hh_hl_is_bullish(self):
        """Higher highs + higher lows → bullish structure."""
        # Create an uptrend with clear swings
        # SW low1 at bar 3, SW high1 at bar 7, SW low2 at bar 11 (higher), SW high2 at bar 15 (higher)
        highs = [50, 51, 52, 50, 52, 54, 56, 60, 58, 56, 55, 54, 56, 58, 60, 65, 63, 61, 60, 59, 58]
        lows =  [48, 49, 50, 45, 50, 52, 54, 58, 56, 54, 53, 49, 54, 56, 58, 63, 61, 59, 58, 57, 56]
        df = _make_df(highs, lows)
        result = detect_structure(df, lookback=3)
        assert result.structure_bias == "bullish"

    def test_lh_ll_is_bearish(self):
        """Lower highs + lower lows → bearish structure."""
        # Downtrend with 2 clear peaks and 2 clear troughs:
        # SH1=70@bar3, SL1=50@bar7, SH2=65@bar11(LH), SL2=45@bar15(LL), bounce@bar17-
        highs = [68, 69, 70, 70, 68, 65, 55, 52, 58, 62, 64, 65, 62, 58, 50, 47, 46, 50, 52, 53, 52]
        lows =  [65, 66, 67, 67, 65, 62, 52, 50, 55, 59, 61, 62, 59, 55, 47, 45, 44, 48, 50, 51, 50]
        df = _make_df(highs, lows)
        result = detect_structure(df, lookback=3)
        assert result.structure_bias == "bearish"


class TestBOS:
    def test_bullish_bos(self):
        """Close above last swing high → bullish BOS."""
        # Peak at bar 5, then price breaks above
        highs =  [50, 52, 54, 56, 58, 60, 58, 56, 54, 56, 58, 62]
        lows =   [48, 50, 52, 54, 56, 58, 56, 54, 52, 54, 56, 60]
        closes = [49, 51, 53, 55, 57, 59, 57, 55, 53, 55, 57, 61]
        df = _make_df(highs, lows, closes)
        result = detect_structure(df, lookback=3)
        assert result.last_bos_direction == "bullish"

    def test_bearish_bos(self):
        """Close below last swing low → bearish BOS."""
        # Trough at bar 5, then price breaks below
        highs =  [60, 58, 56, 54, 52, 50, 52, 54, 56, 54, 52, 48]
        lows =   [58, 56, 54, 52, 50, 45, 50, 52, 54, 52, 50, 43]
        closes = [59, 57, 55, 53, 51, 46, 51, 53, 55, 53, 51, 44]
        df = _make_df(highs, lows, closes)
        result = detect_structure(df, lookback=3)
        assert result.last_bos_direction == "bearish"

    def test_insufficient_data(self):
        """Too few bars → empty StructureState."""
        df = _make_df([50, 51, 52], [48, 49, 50])
        result = detect_structure(df, lookback=5)
        assert result.structure_bias == "neutral"
        assert len(result.swing_highs) == 0
