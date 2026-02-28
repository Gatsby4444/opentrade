"""Tests for volatility conditioning engine."""

import numpy as np
import pandas as pd

from backend.indicators.volatility_engine import compute_vol_condition


def _make_ohlcv(n=200, base_price=100.0, volatility=1.0, base_ts=1000000):
    """Generate synthetic OHLCV data with controllable volatility."""
    np.random.seed(42)
    closes = [base_price]
    for _ in range(n - 1):
        closes.append(closes[-1] + np.random.randn() * volatility)

    highs = [c + abs(np.random.randn()) * volatility * 0.5 for c in closes]
    lows = [c - abs(np.random.randn()) * volatility * 0.5 for c in closes]
    opens = [closes[max(0, i - 1)] for i in range(n)]

    return pd.DataFrame({
        "timestamp": [base_ts + i * 300_000 for i in range(n)],
        "open": opens,
        "high": highs,
        "low": lows,
        "close": closes,
        "volume": [1000.0] * n,
    })


class TestVolCondition:
    def test_returns_default_for_insufficient_data(self):
        """Short DataFrame → default VolCondition."""
        df = _make_ohlcv(n=10)
        result = compute_vol_condition(df)
        assert result.phase == "normal"
        assert result.compression_pct == 50.0

    def test_compression_pct_is_between_0_and_100(self):
        """Compression percentile should be in [0, 100]."""
        df = _make_ohlcv(n=200, volatility=2.0)
        result = compute_vol_condition(df)
        assert 0 <= result.compression_pct <= 100

    def test_atr_acceleration_computed(self):
        """ATR acceleration should be a finite number."""
        df = _make_ohlcv(n=200, volatility=1.5)
        result = compute_vol_condition(df)
        assert np.isfinite(result.atr_acceleration)

    def test_contraction_phase_with_tight_bands(self):
        """Very low volatility at end → contraction phase possible."""
        # Start with normal vol, then tighten dramatically
        np.random.seed(123)
        n = 200
        closes = []
        price = 100.0
        for i in range(n):
            if i < 150:
                price += np.random.randn() * 3.0  # normal vol
            else:
                price += np.random.randn() * 0.1  # very tight
            closes.append(price)

        highs = [c + abs(np.random.randn()) * (3.0 if i < 150 else 0.05) for i, c in enumerate(closes)]
        lows = [c - abs(np.random.randn()) * (3.0 if i < 150 else 0.05) for i, c in enumerate(closes)]
        opens = [closes[max(0, i - 1)] for i in range(n)]

        df = pd.DataFrame({
            "timestamp": [1000000 + i * 300_000 for i in range(n)],
            "open": opens,
            "high": highs,
            "low": lows,
            "close": closes,
            "volume": [1000.0] * n,
        })

        result = compute_vol_condition(df)
        # Should detect contraction since current BB bandwidth is lower than history
        # BB bands lag (20-period), so the compression pct won't be extreme
        assert result.compression_pct < 40  # current bandwidth is in the lower percentile
        assert result.atr_acceleration < 0  # ATR is decreasing

    def test_expansion_with_increasing_vol(self):
        """Rapidly increasing volatility → expansion phase possible."""
        np.random.seed(456)
        n = 200
        closes = []
        price = 100.0
        for i in range(n):
            if i < 180:
                price += np.random.randn() * 0.5
            else:
                price += np.random.randn() * 5.0  # sudden expansion
            closes.append(price)

        highs = [c + abs(np.random.randn()) * (0.5 if i < 180 else 5.0) for i, c in enumerate(closes)]
        lows = [c - abs(np.random.randn()) * (0.5 if i < 180 else 5.0) for i, c in enumerate(closes)]
        opens = [closes[max(0, i - 1)] for i in range(n)]

        df = pd.DataFrame({
            "timestamp": [1000000 + i * 300_000 for i in range(n)],
            "open": opens,
            "high": highs,
            "low": lows,
            "close": closes,
            "volume": [1000.0] * n,
        })

        result = compute_vol_condition(df)
        # ATR acceleration should be positive since vol is increasing
        assert result.atr_acceleration > 0
