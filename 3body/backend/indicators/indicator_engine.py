"""Indicator engine — computes all technical indicators from OHLCV data."""

import numpy as np
import pandas as pd
import pandas_ta as ta

from backend.config import (
    EMA_PERIODS,
    SMA_PERIODS,
    ADX_PERIOD,
    ATR_PERIOD,
    ATR_PERCENTILE_WINDOW,
    BB_PERIOD,
    BB_STD,
    KC_PERIOD,
    KC_ATR_MULT,
    RSI_PERIOD,
    RSI_FAST_PERIOD,
    STOCH_K,
    STOCH_D,
    STOCH_SMOOTH,
    MACD_FAST,
    MACD_SLOW,
    MACD_SIGNAL,
    MOM_PERIOD,
    CCI_PERIOD,
    VOLUME_MA_PERIOD,
    STRUCTURE_PERIOD,
    EMA_SLOPE_LOOKBACK,
)
from backend.models.market_state import (
    MarketState,
    TrendData,
    VolatilityData,
    MomentumData,
    VolumeData,
    StructureData,
)


def compute_market_state(
    df: pd.DataFrame, symbol: str, timeframe: str
) -> MarketState | None:
    """Compute all indicators and return a fully populated MarketState."""
    if df.empty or len(df) < 50:
        return None

    last = df.iloc[-1]
    last_price = float(last["close"])
    timestamp = int(last["timestamp"])

    trend = _compute_trend(df)
    volatility = _compute_volatility(df)
    momentum = _compute_momentum(df)
    volume = _compute_volume(df, last_price)
    structure = _compute_structure(df, last_price, trend, volume)

    # Derive qualitative states
    trend_direction, trend_strength = _derive_trend_state(trend, last_price)
    volatility_state = _derive_volatility_state(volatility)
    compression_state = "squeeze" if volatility.compression else "none"
    volume_state = _derive_volume_state(volume)

    return MarketState(
        symbol=symbol,
        timeframe=timeframe,
        timestamp=timestamp,
        last_price=last_price,
        trend=trend,
        volatility=volatility,
        momentum=momentum,
        volume=volume,
        structure=structure,
        trend_direction=trend_direction,
        trend_strength=trend_strength,
        volatility_state=volatility_state,
        compression_state=compression_state,
        volume_state=volume_state,
    )


# ======================================================================
# TREND
# ======================================================================
def _compute_trend(df: pd.DataFrame) -> TrendData:
    close = df["close"]

    emas = {}
    for p in EMA_PERIODS:
        s = ta.ema(close, length=p)
        emas[f"ema{p}"] = _last(s)

    sma200 = _last(ta.sma(close, length=SMA_PERIODS[0]))

    # EMA200 slope
    ema200_series = ta.ema(close, length=200)
    ema200_slope = None
    if ema200_series is not None and len(ema200_series) >= EMA_SLOPE_LOOKBACK:
        slope_vals = ema200_series.dropna()
        if len(slope_vals) >= EMA_SLOPE_LOOKBACK:
            ema200_slope = float(
                slope_vals.iloc[-1] - slope_vals.iloc[-EMA_SLOPE_LOOKBACK]
            )

    # ADX
    adx_df = ta.adx(df["high"], df["low"], close, length=ADX_PERIOD)
    adx_val = plus_di = minus_di = None
    if adx_df is not None:
        adx_val = _last(adx_df.iloc[:, 0])
        plus_di = _last(adx_df.iloc[:, 1])
        minus_di = _last(adx_df.iloc[:, 2])

    return TrendData(
        **emas,
        sma200=sma200,
        ema200_slope=ema200_slope,
        adx=adx_val,
        plus_di=plus_di,
        minus_di=minus_di,
    )


# ======================================================================
# VOLATILITY
# ======================================================================
def _compute_volatility(df: pd.DataFrame) -> VolatilityData:
    high, low, close = df["high"], df["low"], df["close"]

    atr_series = ta.atr(high, low, close, length=ATR_PERIOD)
    atr_val = _last(atr_series)

    # ATR percentile
    atr_pct = None
    if atr_series is not None:
        valid = atr_series.dropna()
        if len(valid) >= ATR_PERCENTILE_WINDOW:
            window = valid.iloc[-ATR_PERCENTILE_WINDOW:]
            current = valid.iloc[-1]
            atr_pct = float((window < current).sum() / len(window) * 100)
        elif len(valid) > 10:
            current = valid.iloc[-1]
            atr_pct = float((valid < current).sum() / len(valid) * 100)

    # Bollinger Bands
    bb = ta.bbands(close, length=BB_PERIOD, std=BB_STD)
    bb_upper = bb_mid = bb_lower = bb_bandwidth = None
    if bb is not None:
        bb_lower = _last(bb.iloc[:, 0])
        bb_mid = _last(bb.iloc[:, 1])
        bb_upper = _last(bb.iloc[:, 2])
        bb_bw = bb.iloc[:, 3] if bb.shape[1] > 3 else None
        bb_bandwidth = _last(bb_bw) if bb_bw is not None else None
        if bb_bandwidth is None and bb_mid and bb_mid != 0:
            bb_bandwidth = (
                (bb_upper - bb_lower) / bb_mid * 100
                if bb_upper and bb_lower
                else None
            )
        # Normalize: pandas-ta BBB returns percentage (e.g. 1.5 = 1.5%).
        # Convert to decimal ratio for consistent threshold comparison.
        # BB_WIDE_THRESHOLD=0.04 means 4% bandwidth.
        if bb_bandwidth is not None:
            bb_bandwidth = bb_bandwidth / 100.0

    # Keltner Channel
    kc = ta.kc(high, low, close, length=KC_PERIOD, scalar=KC_ATR_MULT)
    kc_lower_val = kc_mid_val = kc_upper_val = None
    if kc is not None:
        kc_lower_val = _last(kc.iloc[:, 0])
        kc_mid_val = _last(kc.iloc[:, 1])
        kc_upper_val = _last(kc.iloc[:, 2])

    # True Range
    tr_series = ta.true_range(high, low, close)
    true_range = _last(tr_series)

    # Compression: BB inside KC
    compression = False
    if all(
        v is not None
        for v in [bb_upper, bb_lower, kc_upper_val, kc_lower_val]
    ):
        compression = bb_upper < kc_upper_val and bb_lower > kc_lower_val

    return VolatilityData(
        atr=atr_val,
        atr_percentile=atr_pct,
        bb_upper=bb_upper,
        bb_mid=bb_mid,
        bb_lower=bb_lower,
        bb_bandwidth=bb_bandwidth,
        kc_upper=kc_upper_val,
        kc_mid=kc_mid_val,
        kc_lower=kc_lower_val,
        true_range=true_range,
        compression=compression,
    )


# ======================================================================
# MOMENTUM
# ======================================================================
def _compute_momentum(df: pd.DataFrame) -> MomentumData:
    close = df["close"]

    rsi14 = _last(ta.rsi(close, length=RSI_PERIOD))
    rsi7 = _last(ta.rsi(close, length=RSI_FAST_PERIOD))

    stoch = ta.stoch(df["high"], df["low"], close, k=STOCH_K, d=STOCH_D, smooth_k=STOCH_SMOOTH)
    stoch_k = stoch_d = None
    if stoch is not None:
        stoch_k = _last(stoch.iloc[:, 0])
        stoch_d = _last(stoch.iloc[:, 1])

    macd_df = ta.macd(close, fast=MACD_FAST, slow=MACD_SLOW, signal=MACD_SIGNAL)
    macd_val = macd_signal = macd_hist = None
    if macd_df is not None:
        macd_val = _last(macd_df.iloc[:, 0])
        macd_hist = _last(macd_df.iloc[:, 1])
        macd_signal = _last(macd_df.iloc[:, 2])

    momentum = _last(ta.mom(close, length=MOM_PERIOD))
    cci = _last(ta.cci(df["high"], df["low"], close, length=CCI_PERIOD))

    return MomentumData(
        rsi14=rsi14,
        rsi7=rsi7,
        stoch_k=stoch_k,
        stoch_d=stoch_d,
        macd=macd_val,
        macd_signal=macd_signal,
        macd_hist=macd_hist,
        momentum=momentum,
        cci=cci,
    )


# ======================================================================
# VOLUME
# ======================================================================
def _compute_volume(df: pd.DataFrame, last_price: float) -> VolumeData:
    vol = df["volume"]
    close = df["close"]

    current_vol = float(vol.iloc[-1])
    vol_ma20 = _last(ta.sma(vol, length=VOLUME_MA_PERIOD))
    relative_volume = (
        current_vol / vol_ma20 if vol_ma20 and vol_ma20 > 0 else None
    )
    spike = relative_volume if relative_volume and relative_volume > 2.0 else None

    # VWAP (cumulative intraday approximation using full buffer)
    typical_price = (df["high"] + df["low"] + df["close"]) / 3
    cum_tp_vol = (typical_price * vol).cumsum()
    cum_vol = vol.cumsum()
    vwap_series = cum_tp_vol / cum_vol
    vwap = _last(vwap_series)

    obv = _last(ta.obv(close, vol))

    return VolumeData(
        volume=current_vol,
        volume_ma20=vol_ma20,
        relative_volume=relative_volume,
        volume_spike=spike,
        vwap=vwap,
        obv=obv,
    )


# ======================================================================
# STRUCTURE
# ======================================================================
def _compute_structure(
    df: pd.DataFrame,
    last_price: float,
    trend: TrendData,
    volume: VolumeData,
) -> StructureData:
    high, low, close = df["high"], df["low"], df["close"]
    period = STRUCTURE_PERIOD

    hh = float(high.rolling(period).max().iloc[-1])
    ll = float(low.rolling(period).min().iloc[-1])
    range_size = hh - ll

    breakout_up = last_price >= hh
    breakout_down = last_price <= ll

    dist_ema200 = None
    if trend.ema200 and trend.ema200 != 0:
        dist_ema200 = (last_price - trend.ema200) / trend.ema200 * 100

    dist_vwap = None
    if volume.vwap and volume.vwap != 0:
        dist_vwap = (last_price - volume.vwap) / volume.vwap * 100

    return StructureData(
        highest_high_20=hh,
        lowest_low_20=ll,
        range_size=range_size,
        breakout_up=breakout_up,
        breakout_down=breakout_down,
        dist_ema200=dist_ema200,
        dist_vwap=dist_vwap,
    )


# ======================================================================
# DERIVED STATES
# ======================================================================
def _derive_trend_state(
    trend: TrendData, price: float
) -> tuple[str, str]:
    # Direction
    above_ema = 0
    for ema in [trend.ema9, trend.ema20, trend.ema50, trend.ema200]:
        if ema is not None and price > ema:
            above_ema += 1

    if above_ema >= 3:
        direction = "bullish"
    elif above_ema <= 1:
        direction = "bearish"
    else:
        direction = "neutral"

    # Strength
    adx = trend.adx
    if adx is not None and adx >= 25:
        strength = "strong"
    elif adx is not None and adx >= 20:
        strength = "moderate"
    else:
        strength = "weak"

    return direction, strength


def _derive_volatility_state(vol: VolatilityData) -> str:
    pct = vol.atr_percentile
    if pct is None:
        return "normal"
    if pct >= 75:
        return "high"
    if pct <= 25:
        return "low"
    return "normal"


def _derive_volume_state(vol: VolumeData) -> str:
    rv = vol.relative_volume
    if rv is None:
        return "normal"
    if rv >= 2.0:
        return "high"
    if rv <= 0.5:
        return "low"
    return "normal"


# ======================================================================
# UTILS
# ======================================================================
def _last(series) -> float | None:
    """Get the last non-NaN value from a pandas Series."""
    if series is None:
        return None
    try:
        val = series.dropna().iloc[-1]
        if np.isnan(val) or np.isinf(val):
            return None
        return round(float(val), 6)
    except (IndexError, TypeError):
        return None
