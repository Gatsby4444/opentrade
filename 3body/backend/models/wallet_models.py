"""Pydantic schemas for wallet API."""

from pydantic import BaseModel, Field
from typing import Optional


class WalletState(BaseModel):
    balance_total: float
    balance_available: float
    balance_reserved: float
    has_open_position: bool
    updated_at: float


class WalletInitRequest(BaseModel):
    initial_balance: float = Field(gt=0)


class WalletDepositRequest(BaseModel):
    amount: float = Field(gt=0)
    note: Optional[str] = None


class WalletWithdrawRequest(BaseModel):
    amount: float = Field(gt=0)
    note: Optional[str] = None


class TransactionRecord(BaseModel):
    id: int
    timestamp: float
    tx_type: str
    amount: float
    balance_after: float
    currency: str
    note: Optional[str]
    meta: Optional[str]


class TransactionListResponse(BaseModel):
    transactions: list[TransactionRecord]
    total_count: int
