"""Context filter — blocks trades that conflict with higher-timeframe context."""

from backend.models.filter_models import FilterResult
from backend.models.risk_models import Direction, TradePlan


class ContextFilter:
    """Evaluates trade plans against MTF context to filter low-quality setups.

    Filters:
      1. HTF direction: block LONG when 1h bearish, block SHORT when 1h bullish
      2. Volatility: skip in extreme low-vol + weak trend
      3. Range: skip if price is in middle 40% of 1h range
    """

    def __init__(self):
        self.enabled = False

    def apply_settings(self, settings) -> None:
        self.enabled = getattr(settings, "context_filter_enabled", False)

    def evaluate(self, trade_plan: TradePlan, mtf_context, market_state) -> FilterResult:
        """Check trade plan against MTF context.  Returns FilterResult."""
        if not self.enabled or mtf_context is None:
            return FilterResult(passed=True)

        reasons: list[str] = []

        # 1. HTF direction filter
        s1h = mtf_context.structure_1h
        if s1h is not None:
            if trade_plan.direction == Direction.LONG and s1h.structure_bias == "bearish":
                reasons.append("HTF_BEARISH_BLOCKS_LONG")
            if trade_plan.direction == Direction.SHORT and s1h.structure_bias == "bullish":
                reasons.append("HTF_BULLISH_BLOCKS_SHORT")

        # 2. Volatility filter — skip in extreme low-vol + weak trend
        vol = mtf_context.vol_condition_5m
        if vol is not None and vol.phase == "contraction":
            trend_strength = market_state.trend_strength
            if trend_strength == "weak":
                reasons.append("LOW_VOL_WEAK_TREND")

        # 3. Range filter — skip if price in middle 40% of 1h range
        ms_1h = mtf_context.tf_1h
        if ms_1h is not None:
            h = ms_1h.volatility.bb_upper
            l = ms_1h.volatility.bb_lower
            if h is not None and l is not None and h > l:
                rng = h - l
                mid_low = l + rng * 0.3
                mid_high = l + rng * 0.7
                price = market_state.last_price
                if mid_low < price < mid_high:
                    reasons.append("PRICE_IN_1H_MID_RANGE")

        return FilterResult(passed=len(reasons) == 0, reasons=reasons)
