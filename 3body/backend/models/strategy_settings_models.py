"""Pydantic models for strategy & regime settings."""

import hashlib
import json
from typing import Optional

from pydantic import BaseModel


class StrategySettings(BaseModel):
    """Full snapshot of strategy settings (read model)."""

    # Regime detection
    regime_adx_trend: float = 25.0
    regime_adx_weak: float = 20.0
    regime_atr_high_pct: float = 70.0
    regime_atr_low_pct: float = 30.0
    regime_bb_wide: float = 0.02

    # Trend Following
    tf_adx_min: float = 20.0
    tf_atr_sl_mult: float = 2.0
    tf_atr_tp_mult: float = 3.0
    tf_pullback_tolerance: float = 0.002

    # Mean Reversion
    mr_rsi_oversold: float = 35.0
    mr_rsi_overbought: float = 65.0
    mr_atr_sl_mult: float = 1.0
    mr_bb_proximity: float = 0.001

    # Breakout Volatility
    bv_atr_sl_mult: float = 1.5
    bv_atr_tp_mult: float = 2.5
    bv_compression_mode: str = "bb_inside_kc"
    bv_compression_lookback: int = 5

    # Trading
    cooldown_bars: int = 1

    # Quant Engine V1
    enable_structure_engine: bool = False
    htf_alignment_required: bool = False
    max_trades_per_day: int = 5
    context_filter_enabled: bool = False

    # Trailing Stop
    trailing_stop_enabled: bool = False
    trailing_atr_trigger: float = 1.0
    trailing_atr_distance: float = 0.5
    breakeven_atr_trigger: float = 1.0

    # Trend Structure V1
    ts_atr_sl_mult: float = 1.5
    ts_atr_tp_mult: float = 3.0

    # Metadata
    updated_at: float = 0.0

    def version_hash(self) -> str:
        """Short hash of settings for tracking which config a trade used."""
        data = self.model_dump(exclude={"updated_at"})
        raw = json.dumps(data, sort_keys=True)
        return hashlib.sha256(raw.encode()).hexdigest()[:12]


class StrategySettingsUpdate(BaseModel):
    """Partial update model — all fields optional."""

    regime_adx_trend: Optional[float] = None
    regime_adx_weak: Optional[float] = None
    regime_atr_high_pct: Optional[float] = None
    regime_atr_low_pct: Optional[float] = None
    regime_bb_wide: Optional[float] = None

    tf_adx_min: Optional[float] = None
    tf_atr_sl_mult: Optional[float] = None
    tf_atr_tp_mult: Optional[float] = None
    tf_pullback_tolerance: Optional[float] = None

    mr_rsi_oversold: Optional[float] = None
    mr_rsi_overbought: Optional[float] = None
    mr_atr_sl_mult: Optional[float] = None
    mr_bb_proximity: Optional[float] = None

    bv_atr_sl_mult: Optional[float] = None
    bv_atr_tp_mult: Optional[float] = None
    bv_compression_mode: Optional[str] = None
    bv_compression_lookback: Optional[int] = None

    cooldown_bars: Optional[int] = None

    enable_structure_engine: Optional[bool] = None
    htf_alignment_required: Optional[bool] = None
    max_trades_per_day: Optional[int] = None
    context_filter_enabled: Optional[bool] = None

    trailing_stop_enabled: Optional[bool] = None
    trailing_atr_trigger: Optional[float] = None
    trailing_atr_distance: Optional[float] = None
    breakeven_atr_trigger: Optional[float] = None

    ts_atr_sl_mult: Optional[float] = None
    ts_atr_tp_mult: Optional[float] = None
