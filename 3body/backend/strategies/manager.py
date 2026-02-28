"""StrategyManager — selects active strategy based on detected market regime."""

import logging
from typing import Optional

from backend.models.market_state import MarketState
from backend.models.risk_models import TradePlan
from backend.regime.regime_detector import RegimeDetector
from backend.regime.regime_models import MarketRegime, RegimeState
from backend.strategies.base_strategy import BaseStrategy

logger = logging.getLogger(__name__)


class StrategyManager:
    """Evaluates all strategies and selects the active one per regime."""

    DEFAULT_REGIME_MAP: dict[MarketRegime, str] = {
        MarketRegime.TRENDING: "trend_structure_v1",
        MarketRegime.RANGING: "mean_reversion_v1",
        MarketRegime.HIGH_VOL: "breakout_vol_v1",
        MarketRegime.LOW_VOL: "trend_following_v1",
    }

    def __init__(
        self,
        strategies: list[BaseStrategy],
        regime_detector: RegimeDetector,
        regime_map: dict[MarketRegime, str] | None = None,
    ):
        self.strategies: dict[str, BaseStrategy] = {
            s.strategy_id: s for s in strategies
        }
        self.regime_detector = regime_detector
        self.current_regime: RegimeState | None = None
        self.regime_map: dict[MarketRegime, str] = (
            dict(regime_map) if regime_map else dict(self.DEFAULT_REGIME_MAP)
        )

    def evaluate(
        self, market_state: MarketState, mtf_context=None,
    ) -> tuple[RegimeState, str, dict[str, Optional[TradePlan]]]:
        """Detect regime, run all strategies, return active ID + all signals.

        Returns:
            regime_state: current detected regime
            active_strategy_id: which strategy is selected for real execution
            all_signals: {strategy_id: TradePlan | None} for every strategy
        """
        regime_state = self.regime_detector.detect(market_state)
        self.current_regime = regime_state

        active_id = self.regime_map.get(regime_state.regime, "mean_reversion_v1")

        all_signals: dict[str, Optional[TradePlan]] = {}
        for sid, strategy in self.strategies.items():
            all_signals[sid] = strategy.generate(market_state, mtf_context=mtf_context)

        logger.info(
            "Regime=%s (conf=%.2f) active=%s signals=%s",
            regime_state.regime.value,
            regime_state.confidence,
            active_id,
            {k: v.direction.value if v else None for k, v in all_signals.items()},
        )

        return regime_state, active_id, all_signals
