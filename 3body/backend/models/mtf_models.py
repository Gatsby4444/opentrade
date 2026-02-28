"""Multi-timeframe context, market structure, and volatility conditioning models."""

from typing import Optional

from pydantic import BaseModel

from backend.models.market_state import MarketState


class SwingPoint(BaseModel):
    """A detected swing high or swing low."""
    price: float
    bar_index: int
    timestamp: int


class StructureState(BaseModel):
    """Market structure analysis for a single timeframe."""
    swing_highs: list[SwingPoint] = []
    swing_lows: list[SwingPoint] = []
    last_bos_direction: Optional[str] = None   # "bullish" | "bearish" | None
    structure_bias: str = "neutral"             # "bullish" | "bearish" | "neutral"
    last_hh: Optional[float] = None
    last_hl: Optional[float] = None
    last_lh: Optional[float] = None
    last_ll: Optional[float] = None


class VolCondition(BaseModel):
    """Volatility conditioning state."""
    phase: str = "normal"          # "contraction" | "expansion" | "normal"
    compression_pct: float = 50.0  # percentile rank of current bb_bandwidth vs history
    atr_acceleration: float = 0.0  # (ATR[0] - ATR[N]) / ATR[N]


class MultiTimeframeContext(BaseModel):
    """Bundles MarketState across 3 timeframes + structure + vol conditioning."""
    tf_5m: MarketState
    tf_15m: Optional[MarketState] = None
    tf_1h: Optional[MarketState] = None

    structure_5m: Optional[StructureState] = None
    structure_15m: Optional[StructureState] = None
    structure_1h: Optional[StructureState] = None

    vol_condition_5m: Optional[VolCondition] = None
