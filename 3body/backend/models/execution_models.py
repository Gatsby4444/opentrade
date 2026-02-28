"""Pydantic schemas for the execution engine."""

from pydantic import BaseModel
from typing import Optional

from backend.models.risk_models import Direction


class Position(BaseModel):
    trade_id: str
    direction: Direction
    entry_price: float
    stop_price: float
    take_profit_price: float
    size_units: float
    notional_usd: float
    margin_required: float
    fees_estimated: float
    risk_reward: float
    strategy_id: str
    open_ts: float

    # Trailing stop state
    trailing_active: bool = False
    breakeven_reached: bool = False
    original_stop_price: float = 0.0
    atr_at_entry: float = 0.0


class PositionResponse(BaseModel):
    trade_id: str
    direction: Direction
    entry_price: float
    stop_price: float
    take_profit_price: float
    size_units: float
    notional_usd: float
    margin_required: float
    fees_estimated: float
    risk_reward: float
    strategy_id: str
    open_ts: float
    live_price: Optional[float] = None
    live_pnl_usd: Optional[float] = None
    live_pnl_pct: Optional[float] = None


class TradeRecord(BaseModel):
    trade_id: str
    open_ts: float
    close_ts: Optional[float] = None
    direction: str
    entry_price: float
    exit_price: Optional[float] = None
    size_units: float
    notional_usd: float
    pnl_usd: Optional[float] = None
    fees_usd: Optional[float] = None
    stop_price: Optional[float] = None
    close_reason: Optional[str] = None
    strategy_id: Optional[str] = None
