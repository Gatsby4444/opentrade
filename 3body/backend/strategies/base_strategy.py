"""Abstract base class for trading strategies."""

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING, Optional

from backend.models.market_state import MarketState
from backend.models.risk_models import TradePlan

if TYPE_CHECKING:
    from backend.models.strategy_settings_models import StrategySettings


class BaseStrategy(ABC):
    """Base class all strategies must inherit from.

    Strategies receive only MarketState and return a TradePlan or None.
    They must NOT access wallet, risk engine, or any external service.
    """

    strategy_id: str = "base"

    @abstractmethod
    def generate(self, market_state: MarketState, **kwargs) -> Optional[TradePlan]:
        """Evaluate market state and return a TradePlan if there is a signal.

        Subclasses may accept additional keyword arguments (e.g. mtf_context)
        via **kwargs for forward compatibility.
        """
        ...

    def apply_settings(self, settings: "StrategySettings") -> None:
        """Apply settings to instance attributes. Override in subclass."""
        pass
