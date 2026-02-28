"""Volatility conditioning engine — compression percentile, ATR acceleration, phase."""

import numpy as np
import pandas as pd
import pandas_ta as ta

from backend.config import ATR_PERIOD, BB_PERIOD, BB_STD
from backend.models.mtf_models import VolCondition


def compute_vol_condition(
    df: pd.DataFrame,
    atr_period: int = ATR_PERIOD,
    accel_lookback: int = 10,
    compression_window: int = 100,
) -> VolCondition:
    """Compute volatility conditioning from OHLCV data.

    - compression_pct: percentile rank of current BB bandwidth within
      the last `compression_window` bars. Low = tight bands = contraction.
    - atr_acceleration: (ATR[-1] - ATR[-accel_lookback]) / ATR[-accel_lookback]
    - phase:
        - "contraction" if compression_pct < 20 AND atr_accel < -0.1
        - "expansion"   if atr_accel > 0.15 OR compression_pct > 80
        - "normal"      otherwise
    """
    if df.empty or len(df) < max(atr_period, BB_PERIOD, accel_lookback) + 5:
        return VolCondition()

    high, low, close = df["high"], df["low"], df["close"]

    # --- BB bandwidth ---
    bb = ta.bbands(close, length=BB_PERIOD, std=BB_STD)
    bb_bandwidth_series = None
    if bb is not None:
        bb_lower = bb.iloc[:, 0]
        bb_mid = bb.iloc[:, 1]
        bb_upper = bb.iloc[:, 2]
        # Compute bandwidth as ratio: (upper - lower) / mid
        bb_bandwidth_series = (bb_upper - bb_lower) / bb_mid.replace(0, np.nan)

    compression_pct = 50.0
    if bb_bandwidth_series is not None:
        valid_bw = bb_bandwidth_series.dropna()
        if len(valid_bw) >= compression_window:
            window = valid_bw.iloc[-compression_window:]
            current_bw = valid_bw.iloc[-1]
            compression_pct = float((window < current_bw).sum() / len(window) * 100)
        elif len(valid_bw) > 10:
            current_bw = valid_bw.iloc[-1]
            compression_pct = float((valid_bw < current_bw).sum() / len(valid_bw) * 100)

    # --- ATR acceleration ---
    atr_series = ta.atr(high, low, close, length=atr_period)
    atr_accel = 0.0
    if atr_series is not None:
        valid_atr = atr_series.dropna()
        if len(valid_atr) > accel_lookback:
            current_atr = valid_atr.iloc[-1]
            past_atr = valid_atr.iloc[-accel_lookback - 1]
            if past_atr > 0:
                atr_accel = float((current_atr - past_atr) / past_atr)

    # --- Phase classification ---
    if compression_pct < 20 and atr_accel < -0.1:
        phase = "contraction"
    elif atr_accel > 0.15 or compression_pct > 80:
        phase = "expansion"
    else:
        phase = "normal"

    return VolCondition(
        phase=phase,
        compression_pct=round(compression_pct, 2),
        atr_acceleration=round(atr_accel, 4),
    )
