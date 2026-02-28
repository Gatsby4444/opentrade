"""Shadow execution engine — paper trades without wallet impact."""

import logging
import time
from uuid import uuid4

from sqlalchemy.orm import Session

from backend.db.models import ShadowTradeRecordRow
from backend.models.risk_models import Direction, OrderPlan
from backend.models.execution_models import Position, TradeRecord

logger = logging.getLogger(__name__)


class ShadowExecutionEngine:
    """Manages a shadow position for a single strategy — no wallet interaction."""

    def __init__(self, strategy_id: str, session: Session):
        self.strategy_id = strategy_id
        self.session = session
        self.position: Position | None = None
        self._trailing_manager = None  # set externally when trailing enabled

    def has_position(self) -> bool:
        return self.position is not None

    def open_position(self, order_plan: OrderPlan, timestamp: float | None = None) -> Position:
        """Open a shadow position — no wallet reserve.

        Args:
            timestamp: Open timestamp in seconds.  Defaults to time.time() (live).
        """
        trade_id = str(uuid4())
        now = timestamp if timestamp is not None else time.time()

        atr = getattr(order_plan, "atr_at_entry", 0.0) or 0.0
        self.position = Position(
            trade_id=trade_id,
            direction=order_plan.direction,
            entry_price=order_plan.entry_price,
            stop_price=order_plan.stop_price,
            take_profit_price=order_plan.take_profit_price,
            size_units=order_plan.size_units,
            notional_usd=order_plan.notional_usd,
            margin_required=order_plan.margin_required,
            fees_estimated=order_plan.fees_estimated,
            risk_reward=order_plan.risk_reward,
            strategy_id=self.strategy_id,
            open_ts=now,
            original_stop_price=order_plan.stop_price,
            atr_at_entry=atr,
        )

        row = ShadowTradeRecordRow(
            trade_id=trade_id,
            open_ts=now,
            direction=order_plan.direction.value,
            entry_price=order_plan.entry_price,
            size_units=order_plan.size_units,
            notional_usd=order_plan.notional_usd,
            fees_usd=order_plan.fees_estimated,
            stop_price=order_plan.stop_price,
            strategy_id=self.strategy_id,
        )
        self.session.add(row)
        self.session.commit()

        logger.info(
            "Shadow position opened [%s]: %s entry=%.2f",
            self.strategy_id, order_plan.direction.value, order_plan.entry_price,
        )
        return self.position

    def close_position(
        self, reason: str, price: float, timestamp: float
    ) -> TradeRecord:
        """Close shadow position — compute PnL but don't touch wallet."""
        pos = self.position
        if pos is None:
            raise ValueError(f"No shadow position to close [{self.strategy_id}]")
        if price <= 0:
            raise ValueError(f"Invalid exit price: {price} (must be > 0)")

        if pos.direction == Direction.LONG:
            pnl = (price - pos.entry_price) * pos.size_units
        else:
            pnl = (pos.entry_price - price) * pos.size_units

        fees = pos.fees_estimated

        row = (
            self.session.query(ShadowTradeRecordRow)
            .filter_by(trade_id=pos.trade_id)
            .first()
        )
        row.close_ts = timestamp
        row.exit_price = price
        row.pnl_usd = round(pnl, 4)
        row.fees_usd = round(fees, 4)
        row.close_reason = reason
        self.session.commit()

        logger.info(
            "Shadow position closed [%s]: reason=%s pnl=%.4f",
            self.strategy_id, reason, pnl,
        )

        trade = self._row_to_record(row)
        self.position = None
        return trade

    def update_on_tick(self, price: float, timestamp: float) -> str | None:
        """Check SL/TP on each tick — same logic as real engine."""
        if self.position is None:
            return None

        pos = self.position

        if pos.direction == Direction.LONG:
            if price <= pos.stop_price:
                self.close_position("SL", pos.stop_price, timestamp)
                return "SL"
            if price >= pos.take_profit_price:
                self.close_position("TP", pos.take_profit_price, timestamp)
                return "TP"
        else:
            if price >= pos.stop_price:
                self.close_position("SL", pos.stop_price, timestamp)
                return "SL"
            if price <= pos.take_profit_price:
                self.close_position("TP", pos.take_profit_price, timestamp)
                return "TP"

        # Trailing stop update — only if position survived
        if self._trailing_manager is not None and self.position is not None:
            new_sl = self._trailing_manager.update(self.position, price)
            if new_sl is not None:
                self.position.stop_price = new_sl
                if not self.position.breakeven_reached:
                    if self.position.direction == Direction.LONG and new_sl >= self.position.entry_price:
                        self.position.breakeven_reached = True
                    elif self.position.direction == Direction.SHORT and new_sl <= self.position.entry_price:
                        self.position.breakeven_reached = True
                self.position.trailing_active = True

        return None

    def get_recent_trades(self, limit: int = 50) -> list[TradeRecord]:
        """Return recent closed shadow trades for this strategy."""
        rows = (
            self.session.query(ShadowTradeRecordRow)
            .filter(
                ShadowTradeRecordRow.close_ts.isnot(None),
                ShadowTradeRecordRow.strategy_id == self.strategy_id,
            )
            .order_by(ShadowTradeRecordRow.id.desc())
            .limit(limit)
            .all()
        )
        return [self._row_to_record(r) for r in rows]

    @staticmethod
    def _row_to_record(row: ShadowTradeRecordRow) -> TradeRecord:
        return TradeRecord(
            trade_id=row.trade_id,
            open_ts=row.open_ts,
            close_ts=row.close_ts,
            direction=row.direction,
            entry_price=row.entry_price,
            exit_price=row.exit_price,
            size_units=row.size_units,
            notional_usd=row.notional_usd,
            pnl_usd=row.pnl_usd,
            fees_usd=row.fees_usd,
            stop_price=row.stop_price,
            close_reason=row.close_reason,
            strategy_id=row.strategy_id,
        )
