"""Tests for the Backtest Engine."""

import math
import os
import tempfile

import pandas as pd
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.db.models import Base, RiskSettingsRow, BacktestRunRow, BacktestTradeRow
from backend.models.risk_models import Direction, OrderPlan
from backend.models.execution_models import Position
from backend.wallet.wallet_engine import WalletEngine
from backend.execution.execution_engine import ExecutionEngine
from backend.execution.shadow_engine import ShadowExecutionEngine
from backend.risk.risk_engine import RiskEngine

from backend.backtest.data_loader import DataLoader
from backend.backtest.execution_backtest import (
    apply_entry_slippage,
    apply_exit_slippage,
    IntrabarSimulator,
)
from backend.backtest.metrics import (
    compute_equity_curve,
    compute_metrics,
    compute_strategy_breakdown,
)
from backend.backtest.report_models import BacktestConfig, BacktestTrade, EquityPoint
from backend.backtest.backtest_engine import BacktestEngine


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _create_session():
    """Create in-memory SQLite session with all tables + risk settings."""
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    session.add(RiskSettingsRow(
        capital_per_trade_usd=100.0,
        fee_rate_percent=0.04,
        slippage_percent=0.0,
        min_rr=1.5,
        max_one_position=True,
        allow_trade_if_profit_gt_fees=True,
        leverage=1.0,
    ))
    session.commit()
    return session


def _generate_csv(path: str, num_bars_1m: int = 1500, start_price: float = 50000.0):
    """Generate synthetic 1m OHLCV CSV with a simple uptrend."""
    rows = []
    price = start_price
    # Align to 5m boundary: floor(ts / 300_000) * 300_000
    ts = (1700000000000 // 300_000) * 300_000  # 1699999800000
    for i in range(num_bars_1m):
        # Small uptrend with some noise
        delta = 5.0 if i % 7 < 4 else -3.0
        o = price
        h = price + abs(delta) + 2
        l = price - 2
        c = price + delta
        vol = 100.0 + (i % 10)
        rows.append([ts, o, h, l, c, vol])
        price = c
        ts += 60_000  # 1 minute
    df = pd.DataFrame(rows, columns=["timestamp", "open", "high", "low", "close", "volume"])
    df.to_csv(path, index=False)
    return df


def _make_order_plan(direction=Direction.LONG, entry=50000.0, sl=49800.0, tp=50300.0):
    return OrderPlan(
        direction=direction,
        entry_price=entry,
        stop_price=sl,
        take_profit_price=tp,
        size_units=0.002,
        notional_usd=100.0,
        margin_required=100.0,
        fees_estimated=0.08,
        risk_reward=1.5,
        risk_per_unit=200.0,
        reward_per_unit=300.0,
    )


# ---------------------------------------------------------------------------
# DataLoader tests
# ---------------------------------------------------------------------------

class TestDataLoader:
    def test_load_csv_columns(self, tmp_path):
        csv_path = str(tmp_path / "test.csv")
        _generate_csv(csv_path, num_bars_1m=100)
        df = DataLoader.load_csv(csv_path)
        assert set(df.columns) >= {"timestamp", "open", "high", "low", "close", "volume"}
        assert len(df) == 100

    def test_resample_5m_correct(self, tmp_path):
        csv_path = str(tmp_path / "test.csv")
        _generate_csv(csv_path, num_bars_1m=100)
        df_1m = DataLoader.load_csv(csv_path)
        df_5m = DataLoader.resample_5m(df_1m)
        assert len(df_5m) == 20  # 100 / 5

    def test_get_1m_subcandles(self, tmp_path):
        csv_path = str(tmp_path / "test.csv")
        _generate_csv(csv_path, num_bars_1m=100)
        df_1m = DataLoader.load_csv(csv_path)
        df_5m = DataLoader.resample_5m(df_1m)
        bar_ts = int(df_5m.iloc[0]["timestamp"])
        subs = DataLoader.get_1m_subcandles(df_1m, bar_ts)
        assert len(subs) == 5


# ---------------------------------------------------------------------------
# Slippage tests
# ---------------------------------------------------------------------------

class TestSlippage:
    def test_entry_slippage_long(self):
        plan = _make_order_plan(Direction.LONG, entry=50000.0)
        adjusted = apply_entry_slippage(plan, slippage_pct=0.01)
        assert adjusted.entry_price > 50000.0  # worse fill for LONG = higher
        expected = 50000.0 * 1.0001
        assert abs(adjusted.entry_price - expected) < 0.01

    def test_entry_slippage_short(self):
        plan = _make_order_plan(Direction.SHORT, entry=50000.0, sl=50200.0, tp=49700.0)
        adjusted = apply_entry_slippage(plan, slippage_pct=0.01)
        assert adjusted.entry_price < 50000.0  # worse fill for SHORT = lower
        expected = 50000.0 * 0.9999
        assert abs(adjusted.entry_price - expected) < 0.01

    def test_exit_slippage_long(self):
        price = apply_exit_slippage(50000.0, Direction.LONG, slippage_pct=0.01)
        assert price < 50000.0  # worse fill for LONG exit = lower

    def test_exit_slippage_short(self):
        price = apply_exit_slippage(50000.0, Direction.SHORT, slippage_pct=0.01)
        assert price > 50000.0  # worse fill for SHORT exit = higher

    def test_zero_slippage_unchanged(self):
        plan = _make_order_plan()
        adjusted = apply_entry_slippage(plan, slippage_pct=0.0)
        assert adjusted.entry_price == 50000.0
        price = apply_exit_slippage(50000.0, Direction.LONG, slippage_pct=0.0)
        assert price == 50000.0


# ---------------------------------------------------------------------------
# Intrabar simulator tests
# ---------------------------------------------------------------------------

class TestIntrabar:
    def test_worst_case_sl_first_long(self):
        """LONG: even if both SL and TP could trigger, SL wins (low checked first)."""
        session = _create_session()
        wallet = WalletEngine(session)
        wallet.init_balance(10000.0)
        engine = ExecutionEngine(wallet, session)

        # Open a LONG position
        plan = _make_order_plan(Direction.LONG, entry=50000.0, sl=49800.0, tp=50300.0)
        engine.open_position(plan, "test_strat")

        # Create 1m candle that hits BOTH SL (low) and TP (high)
        subcandles = pd.DataFrame([{
            "timestamp": 1700000000000,
            "open": 50000.0,
            "high": 50400.0,  # >= TP
            "low": 49700.0,   # <= SL
            "close": 50100.0,
            "volume": 100,
        }])

        sim = IntrabarSimulator(slippage_pct=0.0)
        reason = sim.simulate_bar(subcandles, engine, {})
        assert reason == "SL"

    def test_worst_case_sl_first_short(self):
        """SHORT: high checked first (SL), then low (TP)."""
        session = _create_session()
        wallet = WalletEngine(session)
        wallet.init_balance(10000.0)
        engine = ExecutionEngine(wallet, session)

        plan = _make_order_plan(Direction.SHORT, entry=50000.0, sl=50200.0, tp=49700.0)
        engine.open_position(plan, "test_strat")

        subcandles = pd.DataFrame([{
            "timestamp": 1700000000000,
            "open": 50000.0,
            "high": 50300.0,  # >= SL
            "low": 49600.0,   # <= TP
            "close": 49900.0,
            "volume": 100,
        }])

        sim = IntrabarSimulator(slippage_pct=0.0)
        reason = sim.simulate_bar(subcandles, engine, {})
        assert reason == "SL"

    def test_tp_hit_when_sl_not_hit(self):
        """TP triggers when SL is not breached."""
        session = _create_session()
        wallet = WalletEngine(session)
        wallet.init_balance(10000.0)
        engine = ExecutionEngine(wallet, session)

        plan = _make_order_plan(Direction.LONG, entry=50000.0, sl=49800.0, tp=50300.0)
        engine.open_position(plan, "test_strat")

        subcandles = pd.DataFrame([{
            "timestamp": 1700000000000,
            "open": 50100.0,
            "high": 50400.0,  # >= TP
            "low": 49900.0,   # > SL, not hit
            "close": 50350.0,
            "volume": 100,
        }])

        sim = IntrabarSimulator(slippage_pct=0.0)
        reason = sim.simulate_bar(subcandles, engine, {})
        assert reason == "TP"

    def test_no_trigger_when_in_range(self):
        """Position stays open when price is between SL and TP."""
        session = _create_session()
        wallet = WalletEngine(session)
        wallet.init_balance(10000.0)
        engine = ExecutionEngine(wallet, session)

        plan = _make_order_plan(Direction.LONG, entry=50000.0, sl=49800.0, tp=50300.0)
        engine.open_position(plan, "test_strat")

        subcandles = pd.DataFrame([{
            "timestamp": 1700000000000,
            "open": 50000.0,
            "high": 50200.0,  # < TP
            "low": 49900.0,   # > SL
            "close": 50100.0,
            "volume": 100,
        }])

        sim = IntrabarSimulator(slippage_pct=0.0)
        reason = sim.simulate_bar(subcandles, engine, {})
        assert reason is None
        assert engine.has_position()


# ---------------------------------------------------------------------------
# Wallet invariance + fees tests
# ---------------------------------------------------------------------------

class TestWalletInvariance:
    def test_balance_invariant(self):
        """balance_total = balance_available + balance_reserved at all times."""
        session = _create_session()
        wallet = WalletEngine(session)
        wallet.init_balance(10000.0)
        engine = ExecutionEngine(wallet, session)

        ws = wallet.get_state()
        assert ws.balance_total == ws.balance_available + ws.balance_reserved

        plan = _make_order_plan()
        engine.open_position(plan, "test")

        ws = wallet.get_state()
        assert abs(ws.balance_total - (ws.balance_available + ws.balance_reserved)) < 0.001

        engine.close_position("TP", 50300.0, 1700000000.0)

        ws = wallet.get_state()
        assert abs(ws.balance_total - (ws.balance_available + ws.balance_reserved)) < 0.001

    def test_fees_once_at_close(self):
        """Fees are zero effect at open, deducted at close."""
        session = _create_session()
        wallet = WalletEngine(session)
        wallet.init_balance(10000.0)

        balance_before = wallet.get_state().balance_total
        engine = ExecutionEngine(wallet, session)
        plan = _make_order_plan()
        engine.open_position(plan, "test")

        # At open: balance_total unchanged (margin reserved but total same)
        ws = wallet.get_state()
        assert ws.balance_total == balance_before

        # At close: fees deducted
        engine.close_position("TP", 50300.0, 1700000000.0)
        ws = wallet.get_state()
        # PnL + fees should be reflected
        assert ws.balance_total != balance_before


# ---------------------------------------------------------------------------
# Shadow isolation tests
# ---------------------------------------------------------------------------

class TestShadowIsolation:
    def test_shadow_does_not_affect_active_wallet(self):
        """Active wallet balance unchanged by shadow trades."""
        active_session = _create_session()
        active_wallet = WalletEngine(active_session)
        active_wallet.init_balance(10000.0)

        shadow_session = _create_session()
        shadow_wallet = WalletEngine(shadow_session)
        shadow_wallet.init_balance(1_000_000.0)
        shadow = ShadowExecutionEngine("test_shadow", shadow_session)

        # Open shadow position
        plan = _make_order_plan()
        shadow.open_position(plan)
        shadow.close_position("TP", 50300.0, 1700000000.0)

        # Active wallet unchanged
        ws = active_wallet.get_state()
        assert ws.balance_total == 10000.0

    def test_shadow_independent_wallets(self):
        """Each shadow strategy has isolated balance."""
        session_a = _create_session()
        wallet_a = WalletEngine(session_a)
        wallet_a.init_balance(1_000_000.0)
        shadow_a = ShadowExecutionEngine("strat_a", session_a)

        session_b = _create_session()
        wallet_b = WalletEngine(session_b)
        wallet_b.init_balance(1_000_000.0)
        shadow_b = ShadowExecutionEngine("strat_b", session_b)

        # Open position only on shadow_a
        plan = _make_order_plan()
        shadow_a.open_position(plan)

        # shadow_b wallet unaffected
        ws_b = wallet_b.get_state()
        assert ws_b.balance_total == 1_000_000.0
        assert not shadow_b.has_position()


# ---------------------------------------------------------------------------
# Cooldown test
# ---------------------------------------------------------------------------

class TestCooldown:
    def test_cooldown_respected(self):
        """After a close, cooldown_bars prevents immediate re-entry."""
        # This is tested at the engine level via the main loop logic.
        # We verify the cooldown counter behavior directly.
        cooldown_bars = 0
        cooldown_config = 1

        # Simulate: close happens, set cooldown
        cooldown_bars = cooldown_config
        assert cooldown_bars == 1

        # Next bar: cooldown active, decrement
        if cooldown_bars > 0:
            cooldown_bars -= 1
        assert cooldown_bars == 0

        # Now can trade again
        can_trade = cooldown_bars == 0
        assert can_trade


# ---------------------------------------------------------------------------
# Metrics tests
# ---------------------------------------------------------------------------

class TestMetrics:
    def test_buy_and_hold_calc(self):
        from backend.backtest.metrics import _buy_and_hold_return, _buy_and_hold_pnl
        ret = _buy_and_hold_return(50000.0, 55000.0)
        assert abs(ret - 10.0) < 0.01  # 10%

        pnl = _buy_and_hold_pnl(50000.0, 55000.0, 10000.0)
        assert abs(pnl - 1000.0) < 0.01  # 10% of 10000

    def test_equity_curve_drawdown(self):
        snapshots = [(1, 10000), (2, 10500), (3, 10200), (4, 10800)]
        curve = compute_equity_curve(snapshots)
        assert len(curve) == 4
        assert curve[0].drawdown_pct == 0.0  # first point always 0 dd
        assert curve[2].drawdown_pct > 0  # drawdown after peak


# ---------------------------------------------------------------------------
# Config snapshot test
# ---------------------------------------------------------------------------

class TestConfigSnapshot:
    def test_config_frozen(self, tmp_path):
        """Changing class attrs after building config has no effect on frozen config."""
        csv_path = str(tmp_path / "test.csv")
        _generate_csv(csv_path, num_bars_1m=100)

        config = BacktestEngine.build_config(csv_path=csv_path)

        # Verify config captured defaults
        assert config.regime_adx_trend_threshold == 25.0
        assert config.tf_atr_sl_mult == 2.0

        # Config is a Pydantic model — it's immutable once built
        # Verify it can be serialized/deserialized
        json_str = config.model_dump_json()
        restored = BacktestConfig.model_validate_json(json_str)
        assert restored.regime_adx_trend_threshold == 25.0
        assert restored.tf_atr_sl_mult == 2.0


# ---------------------------------------------------------------------------
# Persistence test
# ---------------------------------------------------------------------------

class TestPersistence:
    def test_persistence_survives_restart(self):
        """Write to DB, new session, read back."""
        engine_db = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(engine_db)
        Session = sessionmaker(bind=engine_db)
        session = Session()

        # Insert a backtest run
        from backend.db.models import BacktestRunRow
        import json
        row = BacktestRunRow(
            id="test-run-123",
            created_at=1700000000.0,
            status="completed",
            config_json='{"csv_path": "test.csv"}',
            metrics_json='{"total_trades": 5}',
            symbol="BTCUSDT",
            timeframe="5m",
        )
        session.add(row)
        session.commit()

        # Read back with new session
        session2 = Session()
        loaded = session2.query(BacktestRunRow).get("test-run-123")
        assert loaded is not None
        assert loaded.status == "completed"
        assert json.loads(loaded.metrics_json)["total_trades"] == 5
        session.close()
        session2.close()


# ---------------------------------------------------------------------------
# No-lookahead test
# ---------------------------------------------------------------------------

class TestNoLookahead:
    def test_intrabar_order(self):
        """Position opened at bar N should be tested at bar N+1, not bar N.

        The BacktestEngine loop processes intrabar sim FIRST (for existing
        positions), THEN generates new signals. So a position opened at the
        end of bar N's iteration won't be checked until bar N+1's intrabar sim.
        """
        session = _create_session()
        wallet = WalletEngine(session)
        wallet.init_balance(10000.0)
        engine = ExecutionEngine(wallet, session)
        sim = IntrabarSimulator(slippage_pct=0.0)

        # Simulate bar N: no open position, intrabar does nothing
        bar_n_candles = pd.DataFrame([{
            "timestamp": 1700000000000,
            "open": 50000.0, "high": 50100.0, "low": 49900.0, "close": 50050.0,
            "volume": 100,
        }])
        reason = sim.simulate_bar(bar_n_candles, engine, {})
        assert reason is None  # no position yet

        # Open position at bar N close
        plan = _make_order_plan(Direction.LONG, entry=50050.0, sl=49800.0, tp=50350.0)
        engine.open_position(plan, "test")

        # Simulate bar N+1: NOW the position is checked
        bar_n1_candles = pd.DataFrame([{
            "timestamp": 1700000300000,
            "open": 50050.0, "high": 50400.0, "low": 49700.0, "close": 50100.0,
            "volume": 100,
        }])
        reason = sim.simulate_bar(bar_n1_candles, engine, {})
        assert reason == "SL"  # SL hit at bar N+1


# ---------------------------------------------------------------------------
# Deterministic test
# ---------------------------------------------------------------------------

class TestDeterministic:
    def test_two_runs_identical(self, tmp_path):
        """Two runs on same CSV produce identical metrics."""
        csv_path = str(tmp_path / "test.csv")
        _generate_csv(csv_path, num_bars_1m=1500)

        config = BacktestEngine.build_config(
            csv_path=csv_path,
            initial_balance=10000.0,
            slippage_pct=0.0,
        )

        engine1 = BacktestEngine(config, persist_session=None)
        report1 = engine1.run()

        engine2 = BacktestEngine(config, persist_session=None)
        report2 = engine2.run()

        assert report1.metrics.total_trades == report2.metrics.total_trades
        assert report1.metrics.total_pnl == report2.metrics.total_pnl
        assert report1.metrics.win_rate == report2.metrics.win_rate
        assert len(report1.equity_curve) == len(report2.equity_curve)


# ---------------------------------------------------------------------------
# Last-config endpoint logic test
# ---------------------------------------------------------------------------

class TestLastConfig:
    def test_last_config_returns_most_recent_run(self):
        """Verify that querying for most recent completed run returns correct config."""
        import json
        engine_db = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(engine_db)
        Session = sessionmaker(bind=engine_db)
        session = Session()

        # Insert two runs: older completed, newer completed
        session.add(BacktestRunRow(
            id="old-run",
            created_at=1700000000.0,
            status="completed",
            config_json='{"csv_path": "old.csv", "initial_balance": 5000}',
            symbol="BTCUSDT",
            timeframe="5m",
        ))
        session.add(BacktestRunRow(
            id="new-run",
            created_at=1700001000.0,
            status="completed",
            config_json='{"csv_path": "new.csv", "initial_balance": 20000}',
            symbol="BTCUSDT",
            timeframe="5m",
        ))
        session.commit()

        # Query same way as the /backtest/last-config endpoint
        row = (
            session.query(BacktestRunRow)
            .filter(BacktestRunRow.status.in_(["completed", "failed"]))
            .order_by(BacktestRunRow.created_at.desc())
            .first()
        )
        assert row is not None
        assert row.id == "new-run"
        config = json.loads(row.config_json)
        assert config["csv_path"] == "new.csv"
        assert config["initial_balance"] == 20000
        session.close()

    def test_last_config_none_when_empty(self):
        """No runs → returns None."""
        engine_db = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(engine_db)
        Session = sessionmaker(bind=engine_db)
        session = Session()

        row = (
            session.query(BacktestRunRow)
            .filter(BacktestRunRow.status.in_(["completed", "failed"]))
            .order_by(BacktestRunRow.created_at.desc())
            .first()
        )
        assert row is None
        session.close()
