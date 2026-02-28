"""Trend Structure strategy — HTF-aligned BOS retest on 5m."""

from typing import Optional

from backend.models.market_state import MarketState
from backend.models.risk_models import Direction, TradePlan
from backend.strategies.base_strategy import BaseStrategy


class TrendStructureStrategy(BaseStrategy):
    """Enter on 5m BOS retest when aligned with 15m structure and 1h trend.

    Entry logic (LONG example):
      1. 1h structure_bias == "bullish"
      2. 15m structure_bias == "bullish"
      3. 5m last_bos_direction == "bullish"
      4. Price retests BOS level (near last swing high that was broken)
      5. EMA20 confirmation: price > EMA20
    Setup quality gates:
      - Min swing distance > 0.5 × ATR (avoid micro-BOS noise)
      - ATR acceleration > 0 (range expanding, not compressing)
    """

    strategy_id = "trend_structure_v1"
    TIMEFRAME = "5m"

    def __init__(self):
        self.atr_sl_mult = 1.5
        self.atr_tp_mult = 3.0

    def apply_settings(self, settings) -> None:
        self.atr_sl_mult = settings.ts_atr_sl_mult
        self.atr_tp_mult = settings.ts_atr_tp_mult

    def generate(self, market_state: MarketState, **kwargs) -> Optional[TradePlan]:
        mtf_context = kwargs.get("mtf_context")
        if mtf_context is None:
            return None

        # Required components
        s5 = mtf_context.structure_5m
        s15 = mtf_context.structure_15m
        s1h = mtf_context.structure_1h
        vol = mtf_context.vol_condition_5m

        if s5 is None or s1h is None:
            return None

        price = market_state.last_price
        atr = market_state.volatility.atr
        ema20 = market_state.trend.ema20

        if atr is None or atr == 0 or price <= 0 or ema20 is None:
            return None

        # Setup quality gate: require range expansion
        if vol is not None and vol.atr_acceleration <= 0:
            return None

        # Determine HTF bias
        bias_1h = s1h.structure_bias
        bias_15m = s15.structure_bias if s15 is not None else None

        # --- LONG ---
        if (
            bias_1h == "bullish"
            and (bias_15m is None or bias_15m == "bullish")
            and s5.last_bos_direction == "bullish"
            and price > ema20
        ):
            # BOS retest: price should be near last broken swing high
            bos_level = self._get_bos_retest_level_long(s5)
            if bos_level is None:
                return None

            # Min swing distance gate
            if not self._check_min_swing_distance(s5, atr, "bullish"):
                return None

            # Price must be near the BOS level (within 1 ATR above it)
            if price < bos_level or price > bos_level + atr:
                return None

            # SL below last swing low, fallback ATR
            sl = self._get_sl_long(s5, price, atr)
            tp = price + atr * self.atr_tp_mult

            if tp <= price or sl >= price:
                return None

            return TradePlan(
                direction=Direction.LONG,
                entry_price=price,
                stop_price=sl,
                take_profit_price=tp,
                timeframe=self.TIMEFRAME,
                strategy_id=self.strategy_id,
                atr_at_entry=atr,
            )

        # --- SHORT ---
        if (
            bias_1h == "bearish"
            and (bias_15m is None or bias_15m == "bearish")
            and s5.last_bos_direction == "bearish"
            and price < ema20
        ):
            bos_level = self._get_bos_retest_level_short(s5)
            if bos_level is None:
                return None

            if not self._check_min_swing_distance(s5, atr, "bearish"):
                return None

            # Price must be near the BOS level (within 1 ATR below it)
            if price > bos_level or price < bos_level - atr:
                return None

            sl = self._get_sl_short(s5, price, atr)
            tp = price - atr * self.atr_tp_mult

            if tp >= price or sl <= price:
                return None

            return TradePlan(
                direction=Direction.SHORT,
                entry_price=price,
                stop_price=sl,
                take_profit_price=tp,
                timeframe=self.TIMEFRAME,
                strategy_id=self.strategy_id,
                atr_at_entry=atr,
            )

        return None

    @staticmethod
    def _get_bos_retest_level_long(s5) -> Optional[float]:
        """For bullish BOS, the level is the last swing high that was broken."""
        if len(s5.swing_highs) < 1:
            return None
        # The last swing high is the one price broke above
        return s5.swing_highs[-1].price

    @staticmethod
    def _get_bos_retest_level_short(s5) -> Optional[float]:
        """For bearish BOS, the level is the last swing low that was broken."""
        if len(s5.swing_lows) < 1:
            return None
        return s5.swing_lows[-1].price

    @staticmethod
    def _check_min_swing_distance(s5, atr: float, direction: str) -> bool:
        """Minimum swing range > 0.5 × ATR to avoid micro-BOS noise."""
        if direction == "bullish":
            if len(s5.swing_highs) < 1 or len(s5.swing_lows) < 1:
                return False
            swing_range = abs(s5.swing_highs[-1].price - s5.swing_lows[-1].price)
        else:
            if len(s5.swing_lows) < 1 or len(s5.swing_highs) < 1:
                return False
            swing_range = abs(s5.swing_highs[-1].price - s5.swing_lows[-1].price)
        return swing_range > 0.5 * atr

    @staticmethod
    def _get_sl_long(s5, price: float, atr: float) -> float:
        """SL below last swing low; fallback: price - ATR * 1.5."""
        if len(s5.swing_lows) >= 1:
            return s5.swing_lows[-1].price
        return price - atr * 1.5

    @staticmethod
    def _get_sl_short(s5, price: float, atr: float) -> float:
        """SL above last swing high; fallback: price + ATR * 1.5."""
        if len(s5.swing_highs) >= 1:
            return s5.swing_highs[-1].price
        return price + atr * 1.5
