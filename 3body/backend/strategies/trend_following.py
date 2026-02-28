"""Trend following strategy — pullback to EMA20/50 in established trends."""

from typing import Optional

from backend.models.market_state import MarketState
from backend.models.risk_models import Direction, TradePlan
from backend.strategies.base_strategy import BaseStrategy


class TrendFollowingStrategy(BaseStrategy):
    """LONG on bullish pullback to EMA20/50, SHORT on bearish pullback.

    Entry: price pulls back near EMA20 or between EMA20 and EMA50.
    Stop: entry - ATR*2.0 (wide for trend continuation).
    TP: entry + ATR*3.0 (R:R = 1.5).
    Guards: ADX > 20, EMAs and ATR available.
    """

    strategy_id = "trend_following_v1"
    TIMEFRAME = "5m"

    def __init__(self):
        self.adx_min = 20.0
        self.atr_sl_mult = 2.0
        self.atr_tp_mult = 3.0
        self.pullback_tolerance = 0.002

    def apply_settings(self, settings) -> None:
        self.adx_min = settings.tf_adx_min
        self.atr_sl_mult = settings.tf_atr_sl_mult
        self.atr_tp_mult = settings.tf_atr_tp_mult
        self.pullback_tolerance = settings.tf_pullback_tolerance

    def generate(self, market_state: MarketState, **kwargs) -> Optional[TradePlan]:
        adx = market_state.trend.adx
        ema20 = market_state.trend.ema20
        ema50 = market_state.trend.ema50
        atr = market_state.volatility.atr
        price = market_state.last_price

        if any(v is None for v in (adx, ema20, ema50, atr)) or atr == 0 or price <= 0:
            return None

        if adx < self.adx_min:
            return None

        # Volume confirmation: require at least average volume
        rel_vol = market_state.volume.relative_volume
        if rel_vol is not None and rel_vol < 0.8:
            return None

        direction = market_state.trend_direction

        if direction == "bullish" and self._is_pullback_long(price, ema20, ema50):
            return TradePlan(
                direction=Direction.LONG,
                entry_price=price,
                stop_price=price - atr * self.atr_sl_mult,
                take_profit_price=price + atr * self.atr_tp_mult,
                timeframe=self.TIMEFRAME,
                strategy_id=self.strategy_id,
            )

        if direction == "bearish" and self._is_pullback_short(price, ema20, ema50):
            return TradePlan(
                direction=Direction.SHORT,
                entry_price=price,
                stop_price=price + atr * self.atr_sl_mult,
                take_profit_price=price - atr * self.atr_tp_mult,
                timeframe=self.TIMEFRAME,
                strategy_id=self.strategy_id,
            )

        return None

    def _is_pullback_long(self, price: float, ema20: float, ema50: float) -> bool:
        """Price between EMA20 and EMA50, or close to EMA20 from above.

        Upper bound: price must not be too far above EMA20 (within tolerance).
        Lower bound: price must be at or above EMA50 (still in bullish structure).
        """
        lower = min(ema20, ema50)
        upper = max(ema20, ema50)
        if lower <= price <= upper:
            return True
        near_ema20 = (
            ema20 * (1 - self.pullback_tolerance)
            <= price
            <= ema20 * (1 + self.pullback_tolerance)
        )
        if near_ema20 and price >= ema50:
            return True
        return False

    def _is_pullback_short(self, price: float, ema20: float, ema50: float) -> bool:
        """Price between EMA20 and EMA50, or close to EMA20 from below.

        Both bounds enforced: price must be within tolerance of EMA20
        AND below EMA50 (still in bearish structure).
        """
        lower = min(ema20, ema50)
        upper = max(ema20, ema50)
        if lower <= price <= upper:
            return True
        near_ema20 = (
            ema20 * (1 - self.pullback_tolerance)
            <= price
            <= ema20 * (1 + self.pullback_tolerance)
        )
        if near_ema20 and price <= ema50:
            return True
        return False
