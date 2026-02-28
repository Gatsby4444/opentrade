"""Market state models — the core data contract for the trading engine."""

from pydantic import BaseModel
from typing import Optional


class TickerData(BaseModel):
    price: float
    change_pct: float
    volume_instant: float
    timestamp: int


class TrendData(BaseModel):
    ema9: Optional[float] = None
    ema20: Optional[float] = None
    ema50: Optional[float] = None
    ema100: Optional[float] = None
    ema200: Optional[float] = None
    sma200: Optional[float] = None
    ema200_slope: Optional[float] = None
    adx: Optional[float] = None
    plus_di: Optional[float] = None
    minus_di: Optional[float] = None


class VolatilityData(BaseModel):
    atr: Optional[float] = None
    atr_percentile: Optional[float] = None
    bb_upper: Optional[float] = None
    bb_mid: Optional[float] = None
    bb_lower: Optional[float] = None
    bb_bandwidth: Optional[float] = None
    kc_upper: Optional[float] = None
    kc_mid: Optional[float] = None
    kc_lower: Optional[float] = None
    true_range: Optional[float] = None
    compression: bool = False


class MomentumData(BaseModel):
    rsi14: Optional[float] = None
    rsi7: Optional[float] = None
    stoch_k: Optional[float] = None
    stoch_d: Optional[float] = None
    macd: Optional[float] = None
    macd_signal: Optional[float] = None
    macd_hist: Optional[float] = None
    momentum: Optional[float] = None
    cci: Optional[float] = None


class VolumeData(BaseModel):
    volume: Optional[float] = None
    volume_ma20: Optional[float] = None
    relative_volume: Optional[float] = None
    volume_spike: Optional[float] = None
    vwap: Optional[float] = None
    obv: Optional[float] = None


class StructureData(BaseModel):
    highest_high_20: Optional[float] = None
    lowest_low_20: Optional[float] = None
    range_size: Optional[float] = None
    breakout_up: bool = False
    breakout_down: bool = False
    dist_ema200: Optional[float] = None
    dist_vwap: Optional[float] = None


class MarketState(BaseModel):
    symbol: str
    timeframe: str
    timestamp: int
    last_price: float

    trend: TrendData = TrendData()
    volatility: VolatilityData = VolatilityData()
    momentum: MomentumData = MomentumData()
    volume: VolumeData = VolumeData()
    structure: StructureData = StructureData()

    # Derived fields — set by indicator engine
    trend_direction: str = "neutral"       # "bullish" | "bearish" | "neutral"
    trend_strength: str = "weak"           # "strong" | "moderate" | "weak"
    volatility_state: str = "normal"       # "high" | "normal" | "low"
    compression_state: str = "none"        # "squeeze" | "none"
    volume_state: str = "normal"           # "high" | "normal" | "low"
