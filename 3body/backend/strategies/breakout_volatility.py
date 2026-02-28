"""Breakout volatility strategy — compression squeeze breakout."""

from collections import deque
from typing import Optional

from backend.models.market_state import MarketState
from backend.models.risk_models import Direction, TradePlan
from backend.strategies.base_strategy import BaseStrategy


class BreakoutVolatilityStrategy(BaseStrategy):
    """LONG on compression + breakout_up, SHORT on compression + breakout_down.

    Entry: current price at the breakout moment.
    Stop: entry - ATR*1.5.
    TP: entry + ATR*2.5 (R:R ~1.67).
    Guards: compression recently active (within lookback window), breakout flags,
    ATR available.
    """

    strategy_id = "breakout_vol_v1"
    TIMEFRAME = "5m"

    def __init__(self):
        self.atr_sl_mult = 1.5
        self.atr_tp_mult = 2.5
        self.compression_mode = "bb_inside_kc"
        self.compression_lookback = 5
        self._compression_buffer: deque[bool] = deque(maxlen=5)

    def apply_settings(self, settings) -> None:
        self.atr_sl_mult = settings.bv_atr_sl_mult
        self.atr_tp_mult = settings.bv_atr_tp_mult
        self.compression_mode = settings.bv_compression_mode
        self.compression_lookback = settings.bv_compression_lookback
        self._compression_buffer = deque(maxlen=max(1, self.compression_lookback))

    def generate(self, market_state: MarketState, **kwargs) -> Optional[TradePlan]:
        # Always update compression buffer (every bar, even if no breakout)
        current_compression = self._check_compression_current(market_state)
        self._compression_buffer.append(current_compression)

        breakout_up = market_state.structure.breakout_up
        breakout_down = market_state.structure.breakout_down
        atr = market_state.volatility.atr
        price = market_state.last_price

        if atr is None or atr == 0 or price <= 0:
            return None

        # Check if compression was active in any of the recent bars
        if not any(self._compression_buffer):
            return None

        # Volume confirmation: breakouts need above-average volume to be valid
        rel_vol = market_state.volume.relative_volume
        if rel_vol is not None and rel_vol < 1.2:
            return None

        if breakout_up:
            return TradePlan(
                direction=Direction.LONG,
                entry_price=price,
                stop_price=price - atr * self.atr_sl_mult,
                take_profit_price=price + atr * self.atr_tp_mult,
                timeframe=self.TIMEFRAME,
                strategy_id=self.strategy_id,
            )

        if breakout_down:
            return TradePlan(
                direction=Direction.SHORT,
                entry_price=price,
                stop_price=price + atr * self.atr_sl_mult,
                take_profit_price=price - atr * self.atr_tp_mult,
                timeframe=self.TIMEFRAME,
                strategy_id=self.strategy_id,
            )

        return None

    def _check_compression_current(self, market_state: MarketState) -> bool:
        """Check if compression is active on the CURRENT bar.

        Modes:
        - bb_inside_kc: strict Bollinger inside Keltner (original)
        - bandwidth_percentile: BB bandwidth in low range + low ATR percentile
        """
        if self.compression_mode == "bandwidth_percentile":
            bw = market_state.volatility.bb_bandwidth
            atr_pct = market_state.volatility.atr_percentile
            if bw is not None and atr_pct is not None:
                return bw < 0.01 and atr_pct < 30
            return False
        # Default: bb_inside_kc (original strict mode)
        return bool(market_state.volatility.compression)
