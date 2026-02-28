"""Mean reversion strategy — RSI + Bollinger Band extremes."""

from typing import Optional

from backend.models.market_state import MarketState
from backend.models.risk_models import Direction, TradePlan
from backend.strategies.base_strategy import BaseStrategy


class MeanReversionStrategy(BaseStrategy):
    """LONG when RSI<35 + price at BB lower, SHORT when RSI>65 + price at BB upper.

    Entry: current price at extremes.
    Stop: entry - ATR*1.0 (tight, fast reversion expected).
    TP: BB mid (mean reversion target).
    Guards: RSI, BB bands, ATR available.
    """

    strategy_id = "mean_reversion_v1"
    TIMEFRAME = "5m"

    def __init__(self):
        self.rsi_oversold = 35.0
        self.rsi_overbought = 65.0
        self.atr_sl_mult = 1.0
        self.bb_proximity = 0.001

    def apply_settings(self, settings) -> None:
        self.rsi_oversold = settings.mr_rsi_oversold
        self.rsi_overbought = settings.mr_rsi_overbought
        self.atr_sl_mult = settings.mr_atr_sl_mult
        self.bb_proximity = settings.mr_bb_proximity

    def generate(self, market_state: MarketState, **kwargs) -> Optional[TradePlan]:
        rsi = market_state.momentum.rsi14
        atr = market_state.volatility.atr
        bb_lower = market_state.volatility.bb_lower
        bb_upper = market_state.volatility.bb_upper
        bb_mid = market_state.volatility.bb_mid
        price = market_state.last_price

        if any(v is None for v in (rsi, atr, bb_lower, bb_upper, bb_mid)):
            return None
        if atr == 0 or price <= 0:
            return None

        # LONG: oversold + at/below BB lower
        if rsi < self.rsi_oversold and price <= bb_lower * (1 + self.bb_proximity):
            tp = bb_mid
            if tp <= price:
                return None
            return TradePlan(
                direction=Direction.LONG,
                entry_price=price,
                stop_price=price - atr * self.atr_sl_mult,
                take_profit_price=tp,
                timeframe=self.TIMEFRAME,
                strategy_id=self.strategy_id,
            )

        # SHORT: overbought + at/above BB upper
        if rsi > self.rsi_overbought and price >= bb_upper * (1 - self.bb_proximity):
            tp = bb_mid
            if tp >= price:
                return None
            return TradePlan(
                direction=Direction.SHORT,
                entry_price=price,
                stop_price=price + atr * self.atr_sl_mult,
                take_profit_price=tp,
                timeframe=self.TIMEFRAME,
                strategy_id=self.strategy_id,
            )

        return None
