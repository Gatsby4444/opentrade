"""Tests for WalletEngine."""

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.db.models import Base
from backend.wallet.wallet_engine import WalletEngine


@pytest.fixture
def session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    return Session()


@pytest.fixture
def wallet(session):
    return WalletEngine(session)


def test_init_balance(wallet):
    state = wallet.init_balance(10000)
    assert state.balance_total == 10000
    assert state.balance_available == 10000
    assert state.balance_reserved == 0
    assert not state.has_open_position


def test_deposit(wallet):
    wallet.init_balance(1000)
    state = wallet.deposit(500, "test deposit")
    assert state.balance_total == 1500
    assert state.balance_available == 1500


def test_deposit_multiple(wallet):
    wallet.init_balance(1000)
    wallet.deposit(200)
    state = wallet.deposit(300)
    assert state.balance_total == 1500


def test_withdraw(wallet):
    wallet.init_balance(1000)
    state = wallet.withdraw(400, "test withdraw")
    assert state.balance_total == 600
    assert state.balance_available == 600


def test_withdraw_insufficient(wallet):
    wallet.init_balance(100)
    with pytest.raises(ValueError, match="Insufficient funds"):
        wallet.withdraw(200)


def test_withdraw_exact_balance(wallet):
    wallet.init_balance(500)
    state = wallet.withdraw(500)
    assert state.balance_total == 0
    assert state.balance_available == 0


def test_transactions_logged(wallet):
    wallet.init_balance(5000)
    wallet.deposit(1000)
    wallet.withdraw(200)

    records, total = wallet.get_transactions()
    assert total == 3
    assert len(records) == 3
    # Most recent first
    assert records[0].tx_type == "WITHDRAW"
    assert records[1].tx_type == "DEPOSIT"
    assert records[2].tx_type == "DEPOSIT"  # initial


def test_transactions_filter(wallet):
    wallet.init_balance(5000)
    wallet.deposit(1000)
    wallet.withdraw(200)

    records, total = wallet.get_transactions(tx_type="WITHDRAW")
    assert total == 1
    assert records[0].tx_type == "WITHDRAW"


def test_init_resets(wallet):
    wallet.init_balance(5000)
    wallet.deposit(1000)
    wallet.withdraw(200)

    state = wallet.init_balance(999)
    assert state.balance_total == 999

    records, total = wallet.get_transactions()
    assert total == 1  # only the new initial deposit
