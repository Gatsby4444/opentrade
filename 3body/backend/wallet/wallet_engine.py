"""Wallet simulation engine — manages virtual trading account."""

import logging
import time

from sqlalchemy.orm import Session

from backend.db.models import WalletStateRow, WalletTransactionRow
from backend.models.wallet_models import (
    WalletState,
    TransactionRecord,
)

logger = logging.getLogger(__name__)


class WalletEngine:
    """Manages a simulated wallet with full transaction ledger."""

    def __init__(self, session: Session):
        self.session = session
        self._ensure_wallet_exists()

    def get_state(self) -> WalletState:
        row = self._get_row()
        return WalletState(
            balance_total=row.balance_total,
            balance_available=row.balance_available,
            balance_reserved=row.balance_reserved,
            has_open_position=row.has_open_position,
            updated_at=row.updated_at,
        )

    def init_balance(self, amount: float) -> WalletState:
        """Reset wallet and set initial balance."""
        if amount <= 0:
            raise ValueError("Initial balance must be positive")

        # Clear all transactions
        self.session.query(WalletTransactionRow).delete()

        row = self._get_row()
        row.balance_total = amount
        row.balance_available = amount
        row.balance_reserved = 0.0
        row.has_open_position = False
        row.updated_at = time.time()

        self._log_transaction("DEPOSIT", amount, f"Initial balance: {amount} USD")
        self.session.commit()

        logger.info("Wallet initialized: %.2f USD", amount)
        return self.get_state()

    def deposit(self, amount: float, note: str | None = None) -> WalletState:
        """Add funds to wallet."""
        if amount <= 0:
            raise ValueError("Deposit amount must be positive")

        row = self._get_row()
        row.balance_total += amount
        row.balance_available += amount
        row.updated_at = time.time()

        self._log_transaction("DEPOSIT", amount, note or f"Deposit {amount} USD")
        self.session.commit()

        logger.info("Deposited %.2f USD (total: %.2f)", amount, row.balance_total)
        return self.get_state()

    def withdraw(self, amount: float, note: str | None = None) -> WalletState:
        """Remove funds from wallet. Refuses if insufficient available balance."""
        if amount <= 0:
            raise ValueError("Withdraw amount must be positive")

        row = self._get_row()
        if amount > row.balance_available:
            raise ValueError(
                f"Insufficient funds: requested {amount:.2f}, "
                f"available {row.balance_available:.2f}"
            )

        row.balance_total -= amount
        row.balance_available -= amount
        row.updated_at = time.time()

        self._log_transaction("WITHDRAW", -amount, note or f"Withdraw {amount} USD")
        self.session.commit()

        logger.info("Withdrew %.2f USD (total: %.2f)", amount, row.balance_total)
        return self.get_state()

    def open_position(self, margin_required: float) -> WalletState:
        """Reserve margin for a new position.

        Invariant: balance_total unchanged (internal transfer available → reserved).
        """
        if margin_required <= 0:
            raise ValueError("Margin must be positive")

        row = self._get_row()
        if margin_required > row.balance_available:
            raise ValueError(
                f"Insufficient available balance for margin: "
                f"need {margin_required:.2f}, available {row.balance_available:.2f}"
            )

        row.balance_available -= margin_required
        row.balance_reserved += margin_required
        row.has_open_position = True
        row.updated_at = time.time()

        self._log_transaction(
            "OPEN", margin_required,
            f"Margin reserved: {margin_required:.2f} USD",
        )
        self.session.commit()

        logger.info("Position opened — margin reserved: %.2f USD", margin_required)
        return self.get_state()

    def close_position(
        self, pnl_usd: float, fees_usd: float, margin_required: float
    ) -> WalletState:
        """Close position: release margin, apply PnL and fees.

        Fees are deducted once here (round-trip). No fees at open.
        Invariant after close: balance_total = balance_available + 0 (reserved=0).
        """
        row = self._get_row()

        # Release margin: reserved → available
        row.balance_reserved -= margin_required
        row.balance_available += margin_required

        # Apply net PnL (pnl - fees) to both total and available
        net = pnl_usd - fees_usd
        row.balance_total += net
        row.balance_available += net

        row.has_open_position = False
        row.updated_at = time.time()

        # Log three separate transactions for auditability
        self._log_transaction(
            "CLOSE", margin_required,
            f"Margin released: {margin_required:.2f} USD",
        )
        self._log_transaction(
            "PNL", pnl_usd,
            f"Realized PnL: {pnl_usd:+.4f} USD",
        )
        self._log_transaction(
            "FEE", -fees_usd,
            f"Fees (round-trip): {fees_usd:.4f} USD",
        )
        self.session.commit()

        logger.info(
            "Position closed — PnL: %.4f, fees: %.4f, net: %.4f",
            pnl_usd, fees_usd, net,
        )
        return self.get_state()

    def get_transactions(
        self, limit: int = 200, tx_type: str | None = None
    ) -> tuple[list[TransactionRecord], int]:
        """Return recent transactions, optionally filtered by type."""
        query = self.session.query(WalletTransactionRow)
        if tx_type:
            query = query.filter(WalletTransactionRow.tx_type == tx_type.upper())

        total = query.count()

        rows = (
            query.order_by(WalletTransactionRow.id.desc())
            .limit(limit)
            .all()
        )

        records = [
            TransactionRecord(
                id=r.id,
                timestamp=r.timestamp,
                tx_type=r.tx_type,
                amount=r.amount,
                balance_after=r.balance_after,
                currency=r.currency,
                note=r.note,
                meta=r.meta_json,
            )
            for r in rows
        ]
        return records, total

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _ensure_wallet_exists(self):
        """Create wallet_state row if it doesn't exist."""
        row = self.session.query(WalletStateRow).first()
        if row is None:
            row = WalletStateRow(
                id=1,
                balance_total=0.0,
                balance_available=0.0,
                balance_reserved=0.0,
                has_open_position=False,
                updated_at=time.time(),
            )
            self.session.add(row)
            self.session.commit()

    def _get_row(self) -> WalletStateRow:
        return self.session.query(WalletStateRow).first()

    def _log_transaction(
        self,
        tx_type: str,
        amount: float,
        note: str | None = None,
        meta_json: str | None = None,
    ):
        row = self._get_row()
        tx = WalletTransactionRow(
            timestamp=time.time(),
            tx_type=tx_type,
            amount=amount,
            balance_after=row.balance_total,
            currency="USD",
            note=note,
            meta_json=meta_json,
        )
        self.session.add(tx)
