"""RegimeDetector — classifies MarketState into a MarketRegime with hysteresis."""

import time
from collections import deque

from backend.models.market_state import MarketState
from backend.regime.regime_models import MarketRegime, RegimeState


class RegimeDetector:
    """Transforms MarketState indicators into a discrete market regime.

    Includes hysteresis: regime must be detected for `stability_window`
    consecutive candles before switching. This prevents whipsawing near
    boundary values.
    """

    def __init__(self):
        self.adx_trend_threshold = 25.0
        self.adx_weak_threshold = 20.0
        self.atr_high_percentile = 70.0
        self.atr_low_percentile = 30.0
        self.bb_wide_threshold = 0.02
        self.stability_window = 3  # candles of consistency before switching
        self._raw_history: deque[MarketRegime] = deque(maxlen=10)
        self._confirmed_regime: MarketRegime = MarketRegime.RANGING

    def apply_settings(self, settings) -> None:
        self.adx_trend_threshold = settings.regime_adx_trend
        self.adx_weak_threshold = settings.regime_adx_weak
        self.atr_high_percentile = settings.regime_atr_high_pct
        self.atr_low_percentile = settings.regime_atr_low_pct
        self.bb_wide_threshold = settings.regime_bb_wide

    def _classify_raw(self, market_state: MarketState) -> tuple[MarketRegime, float]:
        """Classify the raw regime from indicators (no hysteresis)."""
        adx = market_state.trend.adx
        atr_pct = market_state.volatility.atr_percentile
        bb_bw = market_state.volatility.bb_bandwidth

        regime = MarketRegime.RANGING
        confidence = 0.5

        if adx is not None and adx > self.adx_trend_threshold:
            regime = MarketRegime.TRENDING
            confidence = min(1.0, (adx - self.adx_trend_threshold) / 25)
        elif (atr_pct is not None and atr_pct > self.atr_high_percentile
                and bb_bw is not None and bb_bw > self.bb_wide_threshold):
            regime = MarketRegime.HIGH_VOL
            confidence = min(1.0, (atr_pct - self.atr_high_percentile) / 30)
        elif atr_pct is not None and atr_pct < self.atr_low_percentile:
            regime = MarketRegime.LOW_VOL
            confidence = min(1.0, (self.atr_low_percentile - atr_pct) / 30)
        else:
            regime = MarketRegime.RANGING
            if adx is not None:
                confidence = min(1.0, (self.adx_trend_threshold - adx) / 15)
            else:
                confidence = 0.3

        return regime, max(0.0, confidence)

    def detect(self, market_state: MarketState) -> RegimeState:
        adx = market_state.trend.adx
        slope = market_state.trend.ema200_slope
        bb_bw = market_state.volatility.bb_bandwidth
        atr_pct = market_state.volatility.atr_percentile

        raw_regime, confidence = self._classify_raw(market_state)
        self._raw_history.append(raw_regime)

        # Hysteresis: only switch if the new regime has been consistent
        if raw_regime != self._confirmed_regime:
            recent = list(self._raw_history)[-self.stability_window:]
            if len(recent) >= self.stability_window and all(
                r == raw_regime for r in recent
            ):
                self._confirmed_regime = raw_regime
        # Use the confirmed (stable) regime
        regime = self._confirmed_regime

        return RegimeState(
            regime=regime,
            confidence=round(confidence, 2),
            adx=adx,
            ema200_slope=slope,
            bb_bandwidth=bb_bw,
            atr_percentile=atr_pct,
            timestamp=market_state.timestamp,
        )
