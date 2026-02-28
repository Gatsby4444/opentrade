"""Market regime classification models."""

from enum import Enum
from typing import Optional

from pydantic import BaseModel


class MarketRegime(str, Enum):
    TRENDING = "TRENDING"
    RANGING = "RANGING"
    HIGH_VOL = "HIGH_VOL"
    LOW_VOL = "LOW_VOL"


class RegimeState(BaseModel):
    regime: MarketRegime
    confidence: float
    adx: Optional[float] = None
    ema200_slope: Optional[float] = None
    bb_bandwidth: Optional[float] = None
    atr_percentile: Optional[float] = None
    timestamp: int
