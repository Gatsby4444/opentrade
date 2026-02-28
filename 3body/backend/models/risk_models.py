"""Pydantic schemas for risk engine API."""

from pydantic import BaseModel, Field
from typing import Optional
from enum import Enum


class Direction(str, Enum):
    LONG = "LONG"
    SHORT = "SHORT"


class RiskSettings(BaseModel):
    capital_per_trade_usd: float = Field(gt=0)
    fee_rate_percent: float = Field(ge=0)
    slippage_percent: float = Field(ge=0)
    min_rr: float = Field(gt=0)
    max_one_position: bool = True
    allow_trade_if_profit_gt_fees: bool = True
    leverage: float = Field(gt=0, default=1.0)


class RiskSettingsUpdate(BaseModel):
    capital_per_trade_usd: Optional[float] = Field(default=None, gt=0)
    fee_rate_percent: Optional[float] = Field(default=None, ge=0)
    slippage_percent: Optional[float] = Field(default=None, ge=0)
    min_rr: Optional[float] = Field(default=None, gt=0)
    max_one_position: Optional[bool] = None
    allow_trade_if_profit_gt_fees: Optional[bool] = None
    leverage: Optional[float] = Field(default=None, gt=0)


class TradePlan(BaseModel):
    direction: Direction
    entry_price: float = Field(gt=0)
    stop_price: float = Field(gt=0)
    take_profit_price: float = Field(gt=0)
    timeframe: Optional[str] = None
    strategy_id: Optional[str] = None
    atr_at_entry: Optional[float] = None


class OrderPlan(BaseModel):
    direction: Direction
    entry_price: float
    stop_price: float
    take_profit_price: float
    size_units: float
    notional_usd: float
    margin_required: float
    fees_estimated: float
    risk_reward: float
    risk_per_unit: float
    reward_per_unit: float


class RiskValidationResult(BaseModel):
    approved: bool
    order_plan: Optional[OrderPlan] = None
    rejection_reasons: list[str] = []
