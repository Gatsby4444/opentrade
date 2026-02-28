"""Market structure detection — swing highs/lows, HH/HL/LH/LL, and BOS."""

import pandas as pd

from backend.models.mtf_models import StructureState, SwingPoint


def detect_structure(
    df: pd.DataFrame,
    lookback: int = 5,
) -> StructureState:
    """Detect swing highs/lows and classify market structure.

    Works on any timeframe OHLCV DataFrame.

    Swing high: high[i] is the highest high in [i-lookback, i+lookback]
    Swing low: low[i] is the lowest low in [i-lookback, i+lookback]

    Structure bias:
    - bullish: last two swing highs form HH AND last two swing lows form HL
    - bearish: last two swing highs form LH AND last two swing lows form LL
    - neutral: otherwise

    BOS (Break of Structure):
    - bullish BOS: close breaks above the last swing high
    - bearish BOS: close breaks below the last swing low
    """
    if df.empty or len(df) < 2 * lookback + 1:
        return StructureState()

    highs = df["high"].values
    lows = df["low"].values
    timestamps = df["timestamp"].values
    n = len(df)

    swing_highs: list[SwingPoint] = []
    swing_lows: list[SwingPoint] = []

    # Detect swings — need lookback bars on each side
    for i in range(lookback, n - lookback):
        window_start = i - lookback
        window_end = i + lookback + 1  # exclusive

        # Swing high: high[i] is the max of the window
        if highs[i] == max(highs[window_start:window_end]):
            swing_highs.append(SwingPoint(
                price=float(highs[i]),
                bar_index=i,
                timestamp=int(timestamps[i]),
            ))

        # Swing low: low[i] is the min of the window
        if lows[i] == min(lows[window_start:window_end]):
            swing_lows.append(SwingPoint(
                price=float(lows[i]),
                bar_index=i,
                timestamp=int(timestamps[i]),
            ))

    # Classify structure from last 2 swing highs and lows
    last_hh = last_hl = last_lh = last_ll = None
    structure_bias = "neutral"

    has_hh = False
    has_hl = False
    has_lh = False
    has_ll = False

    if len(swing_highs) >= 2:
        sh_prev = swing_highs[-2].price
        sh_last = swing_highs[-1].price
        if sh_last > sh_prev:
            has_hh = True
            last_hh = sh_last
        else:
            has_lh = True
            last_lh = sh_last

    if len(swing_lows) >= 2:
        sl_prev = swing_lows[-2].price
        sl_last = swing_lows[-1].price
        if sl_last > sl_prev:
            has_hl = True
            last_hl = sl_last
        else:
            has_ll = True
            last_ll = sl_last

    if has_hh and has_hl:
        structure_bias = "bullish"
    elif has_lh and has_ll:
        structure_bias = "bearish"

    # BOS detection: does current close break last swing high/low?
    last_close = float(df.iloc[-1]["close"])
    last_bos_direction = None

    if swing_highs and last_close > swing_highs[-1].price:
        last_bos_direction = "bullish"
    elif swing_lows and last_close < swing_lows[-1].price:
        last_bos_direction = "bearish"

    return StructureState(
        swing_highs=swing_highs,
        swing_lows=swing_lows,
        last_bos_direction=last_bos_direction,
        structure_bias=structure_bias,
        last_hh=last_hh,
        last_hl=last_hl,
        last_lh=last_lh,
        last_ll=last_ll,
    )
