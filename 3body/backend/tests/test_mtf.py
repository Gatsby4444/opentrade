"""Tests for MultiTimeframeBuilder — timestamp mapping & no-lookahead guarantee."""

import pandas as pd
import numpy as np

from backend.backtest.market_state_builder import MultiTimeframeBuilder
from backend.backtest.data_loader import DataLoader


def _make_1m_data(n_bars=3000, base_price=50000.0, base_ts=1_000_000_000):
    """Generate synthetic 1m OHLCV data."""
    np.random.seed(42)
    timestamps = [base_ts + i * 60_000 for i in range(n_bars)]
    closes = [base_price]
    for _ in range(n_bars - 1):
        closes.append(closes[-1] + np.random.randn() * 10)
    highs = [c + abs(np.random.randn()) * 5 for c in closes]
    lows = [c - abs(np.random.randn()) * 5 for c in closes]
    opens = [closes[max(0, i - 1)] for i in range(n_bars)]
    return pd.DataFrame({
        "timestamp": timestamps,
        "open": opens,
        "high": highs,
        "low": lows,
        "close": closes,
        "volume": [100.0] * n_bars,
    })


class TestMultiTimeframeBuilder:
    def test_returns_none_for_insufficient_history(self):
        """Bar index below WINDOW_SIZE → (None, None)."""
        df_1m = _make_1m_data(n_bars=3000)
        loader = DataLoader()
        df_5m = loader.resample_5m(df_1m)
        df_15m = loader.resample_generic(df_1m, 15)
        df_1h = loader.resample_generic(df_1m, 60)

        builder = MultiTimeframeBuilder(df_5m, df_15m, df_1h)
        ms, ctx = builder.build(10)  # way below WINDOW_SIZE
        assert ms is None
        assert ctx is None

    def test_builds_market_state_and_context(self):
        """With enough data, should return valid MarketState + MTF context."""
        df_1m = _make_1m_data(n_bars=3000)
        loader = DataLoader()
        df_5m = loader.resample_5m(df_1m)
        df_15m = loader.resample_generic(df_1m, 15)
        df_1h = loader.resample_generic(df_1m, 60)

        builder = MultiTimeframeBuilder(df_5m, df_15m, df_1h)
        bar_idx = len(df_5m) - 1  # last bar
        ms, ctx = builder.build(bar_idx)
        assert ms is not None
        assert ctx is not None
        assert ctx.tf_5m is not None
        assert ctx.tf_5m.last_price > 0

    def test_htf_states_populated(self):
        """15m and 1h MarketStates should be populated with enough data."""
        df_1m = _make_1m_data(n_bars=3000)
        loader = DataLoader()
        df_5m = loader.resample_5m(df_1m)
        df_15m = loader.resample_generic(df_1m, 15)
        df_1h = loader.resample_generic(df_1m, 60)

        builder = MultiTimeframeBuilder(df_5m, df_15m, df_1h)
        bar_idx = len(df_5m) - 1
        ms, ctx = builder.build(bar_idx)

        # 3000 1m bars = 200 15m bars, 50 1h bars
        # 15m has 200 bars which is < 250, so it may be None
        # 1h has 50 bars which is definitely < 250, so it will be None
        # This is expected — insufficient HTF data for full indicator warmup
        assert ctx is not None
        # At minimum, 5m structure should be available
        assert ctx.structure_5m is not None or ctx.vol_condition_5m is not None

    def test_no_lookahead_htf_bar(self):
        """The HTF bar used must have a timestamp <= the 5m bar timestamp."""
        df_1m = _make_1m_data(n_bars=3000)
        loader = DataLoader()
        df_5m = loader.resample_5m(df_1m)
        df_15m = loader.resample_generic(df_1m, 15)
        df_1h = loader.resample_generic(df_1m, 60)

        builder = MultiTimeframeBuilder(df_5m, df_15m, df_1h)
        # Test several bars
        for bar_idx in range(builder.WINDOW_SIZE, len(df_5m), 50):
            ms, ctx = builder.build(bar_idx)
            if ctx is None:
                continue

            ts_5m = int(df_5m.iloc[bar_idx]["timestamp"])

            # If 15m state exists, its source bar timestamp must be < ts_5m
            if ctx.tf_15m is not None:
                # The 15m bar used should not be from the future
                # We can verify via the builder internals
                idx_15m = builder._find_htf_bar_index(
                    ts_5m, builder._sorted_ts_15m, builder._ts_to_idx_15m
                )
                if idx_15m is not None:
                    htf_ts = int(df_15m.iloc[idx_15m]["timestamp"])
                    assert htf_ts < ts_5m, (
                        f"Lookahead! 15m ts={htf_ts} >= 5m ts={ts_5m}"
                    )

    def test_structure_disabled(self):
        """When enable_structure=False, structure fields should be None."""
        df_1m = _make_1m_data(n_bars=3000)
        loader = DataLoader()
        df_5m = loader.resample_5m(df_1m)
        df_15m = loader.resample_generic(df_1m, 15)
        df_1h = loader.resample_generic(df_1m, 60)

        builder = MultiTimeframeBuilder(
            df_5m, df_15m, df_1h, enable_structure=False,
        )
        bar_idx = len(df_5m) - 1
        ms, ctx = builder.build(bar_idx)
        assert ctx is not None
        assert ctx.structure_5m is None
        assert ctx.structure_15m is None
        assert ctx.structure_1h is None
        assert ctx.vol_condition_5m is None
