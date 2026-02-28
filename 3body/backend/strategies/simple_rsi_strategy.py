"""Simple RSI strategy — temporary strategy for pipeline testing."""

from typing import Optional

from backend.models.market_state import MarketState
from backend.models.risk_models import Direction, TradePlan
from backend.strategies.base_strategy import BaseStrategy


class SimpleRSIStrategy(BaseStrategy):
    """LONG when RSI14 < 30, SHORT when RSI14 > 70.

    Stop and TP are derived from ATR(14):
    - LONG: stop = entry - ATR*1.5, tp = entry + ATR*2.0
    - SHORT: stop = entry + ATR*1.5, tp = entry - ATR*2.0
    """

    strategy_id = "simple_rsi_v1"
    TIMEFRAME = "5m"
    RSI_OVERSOLD = 30
    RSI_OVERBOUGHT = 70
    ATR_SL_MULT = 1.5
    ATR_TP_MULT = 2.0

    def generate(self, market_state: MarketState, **kwargs) -> Optional[TradePlan]:
        rsi = market_state.momentum.rsi14
        atr = market_state.volatility.atr
        price = market_state.last_price

        if rsi is None or atr is None or atr == 0 or price <= 0:
            return None

        if rsi < self.RSI_OVERSOLD:
            return TradePlan(
                direction=Direction.LONG,
                entry_price=price,
                stop_price=price - atr * self.ATR_SL_MULT,
                take_profit_price=price + atr * self.ATR_TP_MULT,
                timeframe=self.TIMEFRAME,
                strategy_id=self.strategy_id,
            )

        if rsi > self.RSI_OVERBOUGHT:
            return TradePlan(
                direction=Direction.SHORT,
                entry_price=price,
                stop_price=price + atr * self.ATR_SL_MULT,
                take_profit_price=price - atr * self.ATR_TP_MULT,
                timeframe=self.TIMEFRAME,
                strategy_id=self.strategy_id,
            )

        return None
