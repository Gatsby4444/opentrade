"""Build MarketState from historical 5m data using the existing indicator engine."""

from typing import Optional

import pandas as pd

from backend.indicators.indicator_engine import compute_market_state
from backend.models.market_state import MarketState
from backend.models.mtf_models import MultiTimeframeContext, StructureState, VolCondition
from backend.structure.structure_engine import detect_structure
from backend.indicators.volatility_engine import compute_vol_condition


class MarketStateBuilder:
    """Builds MarketState for each bar in a historical 5m DataFrame.

    Uses a rolling window to feed compute_market_state().
    WINDOW_SIZE=250 ensures EMA200 + ATR_PERCENTILE_WINDOW are fully warmed up.
    """

    WINDOW_SIZE = 250

    def __init__(self, df_5m: pd.DataFrame, symbol: str = "BTCUSDT"):
        self.df = df_5m
        self.symbol = symbol

    def build(self, bar_index: int) -> Optional[MarketState]:
        """Build MarketState for the bar at bar_index.

        Returns None if bar_index < WINDOW_SIZE - 1 (insufficient history).
        """
        if bar_index < self.WINDOW_SIZE - 1:
            return None

        start = bar_index - self.WINDOW_SIZE + 1
        window = self.df.iloc[start: bar_index + 1].reset_index(drop=True)
        return compute_market_state(window, self.symbol, "5m")


class MultiTimeframeBuilder:
    """Builds MarketState + MultiTimeframeContext from 5m, 15m and 1h DataFrames.

    Uses timestamp-based mapping to align 5m bars with their enclosing
    15m and 1h bars.  **No lookahead**: always uses the last CLOSED HTF bar.
    """

    WINDOW_SIZE = 250  # same warm-up requirement per timeframe

    def __init__(
        self,
        df_5m: pd.DataFrame,
        df_15m: pd.DataFrame,
        df_1h: pd.DataFrame,
        symbol: str = "BTCUSDT",
        enable_structure: bool = True,
    ):
        self.df_5m = df_5m
        self.df_15m = df_15m
        self.df_1h = df_1h
        self.symbol = symbol
        self.enable_structure = enable_structure

        # Pre-build timestamp→index maps for HTF lookup
        self._ts_to_idx_15m = self._build_ts_map(df_15m)
        self._ts_to_idx_1h = self._build_ts_map(df_1h)
        self._sorted_ts_15m = sorted(self._ts_to_idx_15m.keys())
        self._sorted_ts_1h = sorted(self._ts_to_idx_1h.keys())

    @staticmethod
    def _build_ts_map(df: pd.DataFrame) -> dict[int, int]:
        """Map each bar timestamp to its DataFrame index."""
        return {int(row["timestamp"]): i for i, row in df.iterrows()}

    def _find_htf_bar_index(self, ts_5m: int, sorted_ts: list[int], ts_map: dict[int, int]) -> Optional[int]:
        """Find the index of the last CLOSED HTF bar at or before ts_5m.

        No lookahead: if ts_5m falls exactly on an HTF open, use the
        previous HTF bar (since that bar isn't closed yet at 5m open time).
        """
        import bisect
        pos = bisect.bisect_right(sorted_ts, ts_5m) - 1
        if pos < 0:
            return None
        # Use the bar BEFORE the current one if timestamps match exactly
        # (the HTF bar that opens at ts_5m isn't closed yet)
        htf_ts = sorted_ts[pos]
        if htf_ts == ts_5m and pos > 0:
            htf_ts = sorted_ts[pos - 1]
        return ts_map.get(htf_ts)

    def _build_htf_state(self, df: pd.DataFrame, bar_idx: int, tf: str) -> Optional[MarketState]:
        """Build MarketState for an HTF bar using a rolling window."""
        if bar_idx is None or bar_idx < self.WINDOW_SIZE - 1:
            return None
        start = bar_idx - self.WINDOW_SIZE + 1
        window = df.iloc[start: bar_idx + 1].reset_index(drop=True)
        return compute_market_state(window, self.symbol, tf)

    def _build_structure(self, df: pd.DataFrame, bar_idx: int, lookback: int = 5) -> Optional[StructureState]:
        """Detect market structure from HTF data up to bar_idx."""
        if not self.enable_structure or bar_idx is None or bar_idx < lookback * 2:
            return None
        window = df.iloc[:bar_idx + 1].reset_index(drop=True)
        return detect_structure(window, lookback=lookback)

    def _build_vol_condition(self, df: pd.DataFrame, bar_idx: int) -> Optional[VolCondition]:
        """Compute volatility condition from 5m data up to bar_idx."""
        if not self.enable_structure or bar_idx is None or bar_idx < 100:
            return None
        window = df.iloc[:bar_idx + 1].reset_index(drop=True)
        return compute_vol_condition(window)

    def build(self, bar_idx_5m: int) -> tuple[Optional[MarketState], Optional[MultiTimeframeContext]]:
        """Build MarketState and MultiTimeframeContext for a 5m bar.

        Returns (MarketState, MultiTimeframeContext) or (None, None) if
        insufficient history.
        """
        if bar_idx_5m < self.WINDOW_SIZE - 1:
            return None, None

        # Build 5m MarketState
        start = bar_idx_5m - self.WINDOW_SIZE + 1
        window_5m = self.df_5m.iloc[start: bar_idx_5m + 1].reset_index(drop=True)
        ms_5m = compute_market_state(window_5m, self.symbol, "5m")
        if ms_5m is None:
            return None, None

        ts_5m = int(self.df_5m.iloc[bar_idx_5m]["timestamp"])

        # Find enclosing HTF bars (no lookahead)
        idx_15m = self._find_htf_bar_index(ts_5m, self._sorted_ts_15m, self._ts_to_idx_15m)
        idx_1h = self._find_htf_bar_index(ts_5m, self._sorted_ts_1h, self._ts_to_idx_1h)

        # Build HTF MarketStates
        ms_15m = self._build_htf_state(self.df_15m, idx_15m, "15m")
        ms_1h = self._build_htf_state(self.df_1h, idx_1h, "1h")

        # Build structure & vol condition
        structure_5m = self._build_structure(self.df_5m, bar_idx_5m, lookback=5)
        structure_15m = self._build_structure(self.df_15m, idx_15m, lookback=5)
        structure_1h = self._build_structure(self.df_1h, idx_1h, lookback=5)
        vol_condition_5m = self._build_vol_condition(self.df_5m, bar_idx_5m)

        ctx = MultiTimeframeContext(
            tf_5m=ms_5m,
            tf_15m=ms_15m,
            tf_1h=ms_1h,
            structure_5m=structure_5m,
            structure_15m=structure_15m,
            structure_1h=structure_1h,
            vol_condition_5m=vol_condition_5m,
        )

        return ms_5m, ctx
