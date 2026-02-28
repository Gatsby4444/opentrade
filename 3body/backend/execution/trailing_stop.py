"""Trailing stop & break-even manager."""

from typing import Optional

from backend.models.risk_models import Direction


class TrailingStopManager:
    """Manages trailing stop and break-even logic for open positions.

    Break-even: if profit >= breakeven_atr_trigger * ATR → move SL to
              entry + 0.1 * ATR (buffer to avoid slippage whipsaw).
    Trailing: if profit >= trailing_atr_trigger * ATR → trail at
              price ∓ trailing_atr_distance * ATR.
    SL only moves in favorable direction (never moves back).
    """

    def __init__(self):
        self.enabled = False
        self.trailing_atr_trigger = 1.0
        self.trailing_atr_distance = 0.5
        self.breakeven_atr_trigger = 1.0

    def apply_settings(self, settings) -> None:
        self.enabled = getattr(settings, "trailing_stop_enabled", False)
        self.trailing_atr_trigger = getattr(settings, "trailing_atr_trigger", 1.0)
        self.trailing_atr_distance = getattr(settings, "trailing_atr_distance", 0.5)
        self.breakeven_atr_trigger = getattr(settings, "breakeven_atr_trigger", 1.0)

    def update(self, position, current_price: float) -> Optional[float]:
        """Compute a new stop-loss price for the position.

        Returns new SL if it should move, or None if no change.
        The caller is responsible for updating position.stop_price.
        """
        if not self.enabled:
            return None

        atr = position.atr_at_entry
        if atr <= 0:
            return None

        entry = position.entry_price
        current_sl = position.stop_price
        direction = position.direction

        if direction == Direction.LONG:
            profit_atr = (current_price - entry) / atr
            new_sl = current_sl

            # Break-even check: move SL to entry + small buffer (0.1 ATR)
            if (
                not position.breakeven_reached
                and profit_atr >= self.breakeven_atr_trigger
            ):
                be_sl = entry + 0.1 * atr  # buffer above entry
                new_sl = max(new_sl, be_sl)

            # Trailing check
            if profit_atr >= self.trailing_atr_trigger:
                trail_sl = current_price - self.trailing_atr_distance * atr
                new_sl = max(new_sl, trail_sl)

            # Only move SL in favorable direction
            if new_sl > current_sl:
                return new_sl

        elif direction == Direction.SHORT:
            profit_atr = (entry - current_price) / atr
            new_sl = current_sl

            # Break-even check: move SL to entry - small buffer (0.1 ATR)
            if (
                not position.breakeven_reached
                and profit_atr >= self.breakeven_atr_trigger
            ):
                be_sl = entry - 0.1 * atr  # buffer below entry
                new_sl = min(new_sl, be_sl)

            # Trailing check
            if profit_atr >= self.trailing_atr_trigger:
                trail_sl = current_price + self.trailing_atr_distance * atr
                new_sl = min(new_sl, trail_sl)

            # Only move SL in favorable direction (lower for SHORT)
            if new_sl < current_sl:
                return new_sl

        return None
