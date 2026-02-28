"""Tests for wallet open_position/close_position with invariance checks."""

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
    w = WalletEngine(session)
    w.init_balance(10000)
    return w


def _assert_invariant(wallet):
    """balance_total == balance_available + balance_reserved at all times."""
    s = wallet.get_state()
    assert s.balance_total == pytest.approx(s.balance_available + s.balance_reserved), (
        f"Invariant violated: total={s.balance_total}, "
        f"available={s.balance_available}, reserved={s.balance_reserved}"
    )


def test_open_position_reserves_margin(wallet):
    margin = 100.0  # e.g. notional=1000, leverage=10

    state = wallet.open_position(margin)

    assert state.balance_available == pytest.approx(9900)
    assert state.balance_reserved == pytest.approx(100)
    assert state.balance_total == pytest.approx(10000)  # unchanged
    assert state.has_open_position is True
    _assert_invariant(wallet)


def test_close_position_with_profit(wallet):
    margin = 100.0
    wallet.open_position(margin)

    # PnL = +50, fees = 0.08 (round-trip deducted once)
    state = wallet.close_position(pnl_usd=50.0, fees_usd=0.08, margin_required=margin)

    net = 50.0 - 0.08  # 49.92
    assert state.balance_total == pytest.approx(10000 + net)
    assert state.balance_available == pytest.approx(10000 + net)
    assert state.balance_reserved == pytest.approx(0)
    assert state.has_open_position is False
    _assert_invariant(wallet)


def test_close_position_with_loss(wallet):
    margin = 100.0
    wallet.open_position(margin)

    # PnL = -30, fees = 0.08
    state = wallet.close_position(pnl_usd=-30.0, fees_usd=0.08, margin_required=margin)

    net = -30.0 - 0.08  # -30.08
    assert state.balance_total == pytest.approx(10000 + net)
    assert state.balance_available == pytest.approx(10000 + net)
    assert state.balance_reserved == pytest.approx(0)
    assert state.has_open_position is False
    _assert_invariant(wallet)


def test_invariance_through_full_lifecycle(wallet):
    """Verify invariant holds after every single operation."""
    _assert_invariant(wallet)

    # Deposit
    wallet.deposit(500)
    _assert_invariant(wallet)
    assert wallet.get_state().balance_total == pytest.approx(10500)

    # Open position (margin)
    wallet.open_position(200)
    _assert_invariant(wallet)
    s = wallet.get_state()
    assert s.balance_available == pytest.approx(10300)
    assert s.balance_reserved == pytest.approx(200)

    # Close with profit
    wallet.close_position(pnl_usd=80, fees_usd=0.16, margin_required=200)
    _assert_invariant(wallet)
    s = wallet.get_state()
    assert s.balance_reserved == pytest.approx(0)
    assert s.balance_total == pytest.approx(10500 + 80 - 0.16)

    # Withdraw
    wallet.withdraw(100)
    _assert_invariant(wallet)
    assert wallet.get_state().balance_total == pytest.approx(10500 + 80 - 0.16 - 100)


def test_fees_deducted_only_at_close(wallet):
    """Fees must NOT be deducted at open. Only once at close."""
    initial = wallet.get_state().balance_total
    margin = 100.0

    # Open — total must not change
    wallet.open_position(margin)
    assert wallet.get_state().balance_total == pytest.approx(initial)

    # Close with zero PnL, fees = 0.08
    wallet.close_position(pnl_usd=0, fees_usd=0.08, margin_required=margin)
    assert wallet.get_state().balance_total == pytest.approx(initial - 0.08)


def test_close_exact_balance_matches(wallet):
    """Verify exact formula: balance_total = initial + pnl - fees."""
    initial = 10000.0
    margin = 100.0
    pnl = 25.5
    fees = 0.12

    wallet.open_position(margin)
    wallet.close_position(pnl_usd=pnl, fees_usd=fees, margin_required=margin)

    expected = initial + pnl - fees
    assert wallet.get_state().balance_total == pytest.approx(expected)
    _assert_invariant(wallet)
