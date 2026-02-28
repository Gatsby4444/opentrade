"""Intrabar execution simulator — checks SL/TP on 1m sub-candles with slippage."""

import logging
from typing import Optional

import pandas as pd

from backend.models.risk_models import Direction, OrderPlan
from backend.execution.execution_engine import ExecutionEngine
from backend.execution.shadow_engine import ShadowExecutionEngine

logger = logging.getLogger(__name__)


def apply_entry_slippage(order_plan: OrderPlan, slippage_pct: float) -> OrderPlan:
    """Adjust entry price for slippage (worse fill).

    LONG: entry goes up.  SHORT: entry goes down.
    Size is recalculated based on the adjusted entry price.
    """
    if slippage_pct == 0.0:
        return order_plan

    s = slippage_pct / 100.0
    if order_plan.direction == Direction.LONG:
        adj_entry = order_plan.entry_price * (1 + s)
    else:
        adj_entry = order_plan.entry_price * (1 - s)

    adj_size = order_plan.notional_usd / adj_entry if adj_entry > 0 else order_plan.size_units

    return order_plan.model_copy(update={
        "entry_price": round(adj_entry, 8),
        "size_units": round(adj_size, 8),
    })


def apply_exit_slippage(
    price: float, direction: Direction, slippage_pct: float,
) -> float:
    """Adjust exit price for slippage (worse fill).

    LONG: exit goes down.  SHORT: exit goes up.
    """
    if price <= 0:
        raise ValueError(f"Invalid exit price before slippage: {price}")
    if slippage_pct == 0.0:
        return price
    if slippage_pct >= 100:
        raise ValueError(f"Slippage {slippage_pct}% >= 100% would produce zero/negative price")
    s = slippage_pct / 100.0
    if direction == Direction.LONG:
        return round(price * (1 - s), 8)
    return round(price * (1 + s), 8)


class IntrabarSimulator:
    """Simulates SL/TP execution within a 5m bar using 1m sub-candles.

    Mode: worst_case — SL checked FIRST on each 1m candle:
      LONG: feed low (SL check), then high (TP check).
      SHORT: feed high (SL check), then low (TP check).

    Conservative trailing order (anti-lookahead):
      1. Check SL/TP on ORIGINAL levels first
      2. If position survived the subcandle → THEN update trailing for next subcandle
    """

    def __init__(self, slippage_pct: float = 0.0, trailing_manager=None):
        self.slippage_pct = slippage_pct
        self.trailing_manager = trailing_manager

    def simulate_bar(
        self,
        subcandles_1m: pd.DataFrame,
        active_engine: ExecutionEngine,
        shadow_engines: dict[str, ShadowExecutionEngine],
    ) -> Optional[str]:
        """Process 1m sub-candles for SL/TP hits.

        Returns the close reason for the active engine ("SL" or "TP")
        or None if position stayed open.
        """
        active_close_reason: Optional[str] = None

        for _, candle in subcandles_1m.iterrows():
            ts = float(candle["timestamp"]) / 1000.0
            low = float(candle["low"])
            high = float(candle["high"])

            # Active engine
            if active_close_reason is None and active_engine.has_position():
                active_close_reason = self._simulate_candle(
                    active_engine, low, high, ts,
                )

            # Shadow engines
            for shadow in shadow_engines.values():
                if shadow.has_position():
                    self._simulate_candle(shadow, low, high, ts)

        return active_close_reason

    def _simulate_candle(
        self,
        engine: ExecutionEngine | ShadowExecutionEngine,
        low: float,
        high: float,
        ts: float,
    ) -> Optional[str]:
        """Worst-case SL/TP check on a single 1m candle.

        Applies exit slippage to close price before closing.
        """
        pos = engine.position
        if pos is None:
            return None

        if pos.direction == Direction.LONG:
            # SL first: check low
            if low <= pos.stop_price:
                exit_price = apply_exit_slippage(
                    pos.stop_price, Direction.LONG, self.slippage_pct,
                )
                engine.close_position("SL", exit_price, ts)
                return "SL"
            # TP second: check high
            if high >= pos.take_profit_price:
                exit_price = apply_exit_slippage(
                    pos.take_profit_price, Direction.LONG, self.slippage_pct,
                )
                engine.close_position("TP", exit_price, ts)
                return "TP"
            # Trailing: update AFTER survival, using high (best price during candle)
            if self.trailing_manager is not None:
                new_sl = self.trailing_manager.update(pos, high)
                if new_sl is not None:
                    pos.stop_price = new_sl
                    if not pos.breakeven_reached and new_sl >= pos.entry_price:
                        pos.breakeven_reached = True
                    pos.trailing_active = True
        else:  # SHORT
            # SL first: check high
            if high >= pos.stop_price:
                exit_price = apply_exit_slippage(
                    pos.stop_price, Direction.SHORT, self.slippage_pct,
                )
                engine.close_position("SL", exit_price, ts)
                return "SL"
            # TP second: check low
            if low <= pos.take_profit_price:
                exit_price = apply_exit_slippage(
                    pos.take_profit_price, Direction.SHORT, self.slippage_pct,
                )
                engine.close_position("TP", exit_price, ts)
                return "TP"
            # Trailing: update AFTER survival, using low (best price during candle)
            if self.trailing_manager is not None:
                new_sl = self.trailing_manager.update(pos, low)
                if new_sl is not None:
                    pos.stop_price = new_sl
                    if not pos.breakeven_reached and new_sl <= pos.entry_price:
                        pos.breakeven_reached = True
                    pos.trailing_active = True

        return None
