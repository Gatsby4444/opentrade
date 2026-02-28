"""Execution engine — manages active position, SL/TP monitoring, trade persistence."""

import logging
import time
from uuid import uuid4

from sqlalchemy.orm import Session

from backend.db.models import TradeRecordRow
from backend.models.risk_models import Direction, OrderPlan
from backend.models.execution_models import Position, TradeRecord
from backend.wallet.wallet_engine import WalletEngine

logger = logging.getLogger(__name__)


class ExecutionEngine:
    """Manages the single active position lifecycle."""

    def __init__(self, wallet_engine: WalletEngine, session: Session):
        self.wallet_engine = wallet_engine
        self.session = session
        self.position: Position | None = None
        self._trailing_manager = None  # set externally when trailing enabled
        self._restore_position()

    def has_position(self) -> bool:
        return self.position is not None

    def open_position(self, order_plan: OrderPlan, strategy_id: str, timestamp: float | None = None) -> Position:
        """Open a new position: reserve margin, persist trade record.

        Args:
            timestamp: Open timestamp in seconds.  Defaults to time.time() (live).
                       Backtest passes candle_ts_ms / 1000 for historical accuracy.
        """
        trade_id = str(uuid4())
        now = timestamp if timestamp is not None else time.time()

        # 1. Reserve margin in wallet
        self.wallet_engine.open_position(order_plan.margin_required)

        # 2. Build position object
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
            strategy_id=strategy_id,
            open_ts=now,
            original_stop_price=order_plan.stop_price,
            atr_at_entry=atr,
        )

        # 3. Persist to DB
        row = TradeRecordRow(
            trade_id=trade_id,
            open_ts=now,
            direction=order_plan.direction.value,
            entry_price=order_plan.entry_price,
            size_units=order_plan.size_units,
            notional_usd=order_plan.notional_usd,
            fees_usd=order_plan.fees_estimated,
            stop_price=order_plan.stop_price,
            strategy_id=strategy_id,
        )
        self.session.add(row)
        self.session.commit()

        logger.info(
            "Position opened: %s %s entry=%.2f sl=%.2f tp=%.2f size=%.6f margin=%.2f",
            order_plan.direction.value, trade_id,
            order_plan.entry_price, order_plan.stop_price,
            order_plan.take_profit_price, order_plan.size_units,
            order_plan.margin_required,
        )
        return self.position

    def close_position(
        self, reason: str, price: float, timestamp: float
    ) -> TradeRecord:
        """Close active position, compute PnL, settle wallet, update DB."""
        pos = self.position
        if pos is None:
            raise ValueError("No active position to close")
        if price <= 0:
            raise ValueError(f"Invalid exit price: {price} (must be > 0)")

        # PnL on notional (not margin)
        if pos.direction == Direction.LONG:
            pnl = (price - pos.entry_price) * pos.size_units
        else:
            pnl = (pos.entry_price - price) * pos.size_units

        fees = pos.fees_estimated  # round-trip, deducted once here

        # 1. Settle wallet (release margin, apply PnL and fees)
        self.wallet_engine.close_position(pnl, fees, pos.margin_required)

        # 2. Update DB record
        row = (
            self.session.query(TradeRecordRow)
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
            "Position closed: %s %s reason=%s exit=%.2f pnl=%.4f fees=%.4f",
            pos.direction.value, pos.trade_id, reason, price, pnl, fees,
        )

        # 3. Build result and clear position
        trade = self._row_to_record(row)
        self.position = None
        return trade

    def update_on_tick(self, price: float, timestamp: float) -> str | None:
        """Check SL/TP triggers on each tick. Returns close reason or None.

        Realistic tick-by-tick logic: first level touched triggers closure.
        SL checked first (conservative rule for edge cases in tests).
        """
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
        else:  # SHORT
            if price >= pos.stop_price:
                self.close_position("SL", pos.stop_price, timestamp)
                return "SL"
            if price <= pos.take_profit_price:
                self.close_position("TP", pos.take_profit_price, timestamp)
                return "TP"

        # Trailing stop update — only if position survived SL/TP check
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
        """Return recent closed trades from DB."""
        rows = (
            self.session.query(TradeRecordRow)
            .filter(TradeRecordRow.close_ts.isnot(None))
            .order_by(TradeRecordRow.id.desc())
            .limit(limit)
            .all()
        )
        return [self._row_to_record(r) for r in rows]

    def _restore_position(self):
        """On startup, restore unclosed position from DB if any."""
        row = (
            self.session.query(TradeRecordRow)
            .filter(TradeRecordRow.close_ts.is_(None))
            .first()
        )
        if row is None:
            return

        self.position = Position(
            trade_id=row.trade_id,
            direction=Direction(row.direction),
            entry_price=row.entry_price,
            stop_price=0,  # will be overwritten below
            take_profit_price=0,
            size_units=row.size_units,
            notional_usd=row.notional_usd,
            margin_required=0,
            fees_estimated=row.fees_usd or 0,
            risk_reward=0,
            strategy_id=row.strategy_id or "",
            open_ts=row.open_ts,
        )
        # Note: stop/tp/margin not stored in trade_records.
        # For full restore we'd need extra columns or a separate table.
        # For V1, restored positions will need manual close.
        logger.warning(
            "Restored unclosed position from DB: %s %s (SL/TP lost — manual close needed)",
            row.direction, row.trade_id,
        )

    @staticmethod
    def _row_to_record(row: TradeRecordRow) -> TradeRecord:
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
