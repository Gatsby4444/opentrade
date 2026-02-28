"""Critical PnL, leverage, and timestamp validation tests.

These tests verify the mathematical correctness of the core trading engine.
They are meant to catch regressions in position sizing, PnL formulas,
and timestamp handling.
"""

import math
import pytest

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.db.models import Base, RiskSettingsRow
from backend.risk.risk_engine import RiskEngine
from backend.execution.execution_engine import ExecutionEngine
from backend.execution.shadow_engine import ShadowExecutionEngine
from backend.wallet.wallet_engine import WalletEngine
from backend.models.risk_models import Direction, TradePlan
from backend.models.wallet_models import WalletState
from backend.backtest.execution_backtest import apply_exit_slippage


def _create_session(
    capital=100.0, fee_pct=0.04, leverage=1.0, balance=10000.0, min_rr=1.5,
):
    """Create an in-memory DB session with risk settings."""
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    session.add(RiskSettingsRow(
        capital_per_trade_usd=capital,
        fee_rate_percent=fee_pct,
        slippage_percent=0.0,
        min_rr=min_rr,
        leverage=leverage,
    ))
    session.commit()
    return session


# ===================================================================
# Test 1: LONG PnL simple
# ===================================================================
class TestLongPnL:
    def test_long_profit_100_units(self):
        """Capital=100$, lev=1, entry=100, exit=110 → PnL = +10$."""
        session = _create_session(capital=100, leverage=1.0, min_rr=1.0)
        wallet = WalletEngine(session)
        wallet.init_balance(10000.0)
        risk = RiskEngine(session)
        execution = ExecutionEngine(wallet, session)

        plan = TradePlan(
            direction=Direction.LONG,
            entry_price=100.0,
            stop_price=90.0,
            take_profit_price=110.0,
            strategy_id="test",
        )
        result = risk.validate(plan, wallet.get_state())
        assert result.approved

        # notional = 100 × 1 = 100$
        # size_units = 100 / 100 = 1.0
        assert result.order_plan.notional_usd == 100.0
        assert result.order_plan.size_units == 1.0
        assert result.order_plan.margin_required == 100.0

        execution.open_position(result.order_plan, "test", timestamp=1000.0)
        trade = execution.close_position("TP", 110.0, 1001.0)

        # PnL = (110 - 100) × 1.0 = +10.0
        assert trade.pnl_usd == 10.0
        assert trade.exit_price == 110.0

    def test_long_loss_100_units(self):
        """Capital=100$, lev=1, entry=100, SL=95 → PnL = -5$."""
        session = _create_session(capital=100, leverage=1.0, min_rr=1.0)
        wallet = WalletEngine(session)
        wallet.init_balance(10000.0)
        risk = RiskEngine(session)
        execution = ExecutionEngine(wallet, session)

        plan = TradePlan(
            direction=Direction.LONG,
            entry_price=100.0,
            stop_price=95.0,
            take_profit_price=110.0,
            strategy_id="test",
        )
        result = risk.validate(plan, wallet.get_state())
        assert result.approved

        execution.open_position(result.order_plan, "test", timestamp=1000.0)
        trade = execution.close_position("SL", 95.0, 1001.0)

        # PnL = (95 - 100) × 1.0 = -5.0
        assert trade.pnl_usd == -5.0


# ===================================================================
# Test 2: SHORT PnL simple
# ===================================================================
class TestShortPnL:
    def test_short_profit(self):
        """Capital=100$, lev=1, entry=100, exit=90 → PnL = +10$."""
        session = _create_session(capital=100, leverage=1.0, min_rr=1.0)
        wallet = WalletEngine(session)
        wallet.init_balance(10000.0)
        risk = RiskEngine(session)
        execution = ExecutionEngine(wallet, session)

        plan = TradePlan(
            direction=Direction.SHORT,
            entry_price=100.0,
            stop_price=110.0,
            take_profit_price=90.0,
            strategy_id="test",
        )
        result = risk.validate(plan, wallet.get_state())
        assert result.approved

        execution.open_position(result.order_plan, "test", timestamp=1000.0)
        trade = execution.close_position("TP", 90.0, 1001.0)

        # PnL = (100 - 90) × 1.0 = +10.0
        assert trade.pnl_usd == 10.0

    def test_short_loss(self):
        """Capital=100$, lev=1, entry=100, SL=105 → PnL = -5$."""
        session = _create_session(capital=100, leverage=1.0, min_rr=1.0)
        wallet = WalletEngine(session)
        wallet.init_balance(10000.0)
        risk = RiskEngine(session)
        execution = ExecutionEngine(wallet, session)

        plan = TradePlan(
            direction=Direction.SHORT,
            entry_price=100.0,
            stop_price=105.0,
            take_profit_price=90.0,
            strategy_id="test",
        )
        result = risk.validate(plan, wallet.get_state())
        assert result.approved

        execution.open_position(result.order_plan, "test", timestamp=1000.0)
        trade = execution.close_position("SL", 105.0, 1001.0)

        # PnL = (100 - 105) × 1.0 = -5.0
        assert trade.pnl_usd == -5.0


# ===================================================================
# Test 3: Leverage amplifies position
# ===================================================================
class TestLeverage:
    def test_leverage_10x_multiplies_notional(self):
        """Capital=20$, lev=10, entry=100 → notional=200$, size=2.0, margin=20$."""
        session = _create_session(capital=20, leverage=10.0, min_rr=1.0)
        risk = RiskEngine(session)
        wallet_state = WalletState(
            balance_total=1000, balance_available=1000,
            balance_reserved=0, has_open_position=False, updated_at=0,
        )

        plan = TradePlan(
            direction=Direction.LONG,
            entry_price=100.0,
            stop_price=90.0,
            take_profit_price=110.0,
            strategy_id="test",
        )
        result = risk.validate(plan, wallet_state)
        assert result.approved

        assert result.order_plan.notional_usd == 200.0  # 20 × 10
        assert result.order_plan.size_units == 2.0       # 200 / 100
        assert result.order_plan.margin_required == 20.0  # capital = 20$

    def test_leverage_40x_pnl(self):
        """Capital=20$, lev=40, entry=66000, SHORT to 65293 → PnL should be significant."""
        session = _create_session(capital=20, leverage=40.0, min_rr=1.0, fee_pct=0.04)
        wallet = WalletEngine(session)
        wallet.init_balance(10000.0)
        risk = RiskEngine(session)
        execution = ExecutionEngine(wallet, session)

        plan = TradePlan(
            direction=Direction.SHORT,
            entry_price=66000.0,
            stop_price=67000.0,
            take_profit_price=65000.0,
            strategy_id="test",
        )
        result = risk.validate(plan, wallet.get_state())
        assert result.approved

        # notional = 20 × 40 = 800$
        # size_units = 800 / 66000 ≈ 0.01212 BTC
        # margin = 20$
        assert result.order_plan.notional_usd == 800.0
        assert abs(result.order_plan.size_units - 800 / 66000) < 1e-6
        assert result.order_plan.margin_required == 20.0

        execution.open_position(result.order_plan, "test", timestamp=1000.0)
        trade = execution.close_position("TP", 65293.0, 1001.0)

        # PnL = (66000 - 65293) × (800/66000) = 707 × 0.01212 ≈ 8.57$
        expected_pnl = (66000.0 - 65293.0) * (800.0 / 66000.0)
        assert abs(trade.pnl_usd - expected_pnl) < 0.01
        assert trade.pnl_usd > 5.0  # definitely not 0.22$!

    def test_leverage_1x_gives_small_pnl(self):
        """Capital=20$, lev=1, same trade → PnL ≈ 0.21$ (what user was seeing)."""
        session = _create_session(capital=20, leverage=1.0, min_rr=1.0, fee_pct=0.04)
        wallet = WalletEngine(session)
        wallet.init_balance(10000.0)
        risk = RiskEngine(session)
        execution = ExecutionEngine(wallet, session)

        plan = TradePlan(
            direction=Direction.SHORT,
            entry_price=66000.0,
            stop_price=67000.0,
            take_profit_price=65000.0,
            strategy_id="test",
        )
        result = risk.validate(plan, wallet.get_state())
        assert result.approved

        # notional = 20 × 1 = 20$ (this was the old broken behavior)
        # size = 20/66000 ≈ 0.000303 BTC
        assert result.order_plan.notional_usd == 20.0
        assert result.order_plan.size_units < 0.001

        execution.open_position(result.order_plan, "test", timestamp=1000.0)
        trade = execution.close_position("TP", 65293.0, 1001.0)

        # PnL ≈ 707 × 0.000303 ≈ 0.214$ — confirms the old bug
        assert trade.pnl_usd < 1.0  # tiny, confirming the old broken behavior


# ===================================================================
# Test 4: Exit price validation
# ===================================================================
class TestExitPriceValidation:
    def test_exit_price_zero_raises(self):
        """exit_price=0 must raise ValueError."""
        session = _create_session(capital=100, leverage=1.0, min_rr=1.0)
        wallet = WalletEngine(session)
        wallet.init_balance(10000.0)
        risk = RiskEngine(session)
        execution = ExecutionEngine(wallet, session)

        plan = TradePlan(
            direction=Direction.LONG,
            entry_price=100.0,
            stop_price=90.0,
            take_profit_price=110.0,
            strategy_id="test",
        )
        result = risk.validate(plan, wallet.get_state())
        execution.open_position(result.order_plan, "test", timestamp=1000.0)

        with pytest.raises(ValueError, match="Invalid exit price"):
            execution.close_position("SL", 0.0, 1001.0)

    def test_exit_price_negative_raises(self):
        """exit_price < 0 must raise ValueError."""
        session = _create_session(capital=100, leverage=1.0, min_rr=1.0)
        wallet = WalletEngine(session)
        wallet.init_balance(10000.0)
        execution = ExecutionEngine(wallet, session)
        risk = RiskEngine(session)

        plan = TradePlan(
            direction=Direction.LONG,
            entry_price=100.0,
            stop_price=90.0,
            take_profit_price=110.0,
            strategy_id="test",
        )
        result = risk.validate(plan, wallet.get_state())
        execution.open_position(result.order_plan, "test", timestamp=1000.0)

        with pytest.raises(ValueError, match="Invalid exit price"):
            execution.close_position("SL", -10.0, 1001.0)


# ===================================================================
# Test 5: Slippage validation
# ===================================================================
class TestSlippageValidation:
    def test_slippage_100_raises(self):
        """slippage >= 100% must raise."""
        with pytest.raises(ValueError, match="Slippage"):
            apply_exit_slippage(100.0, Direction.LONG, 100.0)

    def test_price_zero_raises(self):
        """price=0 must raise."""
        with pytest.raises(ValueError, match="Invalid exit price"):
            apply_exit_slippage(0.0, Direction.LONG, 0.5)


# ===================================================================
# Test 6: Timestamp correctness
# ===================================================================
class TestTimestamps:
    def test_backtest_uses_candle_timestamp(self):
        """Position open_ts should be the candle timestamp, not system clock."""
        session = _create_session(capital=100, leverage=1.0, min_rr=1.0)
        wallet = WalletEngine(session)
        wallet.init_balance(10000.0)
        risk = RiskEngine(session)
        execution = ExecutionEngine(wallet, session)

        plan = TradePlan(
            direction=Direction.LONG,
            entry_price=100.0,
            stop_price=90.0,
            take_profit_price=110.0,
            strategy_id="test",
        )
        result = risk.validate(plan, wallet.get_state())

        # Simulate backtest: candle at 2024-01-01T00:00:00 UTC in seconds
        candle_ts_sec = 1704067200.0
        execution.open_position(result.order_plan, "test", timestamp=candle_ts_sec)

        assert execution.position.open_ts == candle_ts_sec
        # Year should be 2024, not 58xxx
        import datetime
        dt = datetime.datetime.fromtimestamp(execution.position.open_ts, tz=datetime.timezone.utc)
        assert dt.year == 2024

    def test_close_timestamp_is_candle_time(self):
        """Close timestamp should match the candle time."""
        session = _create_session(capital=100, leverage=1.0, min_rr=1.0)
        wallet = WalletEngine(session)
        wallet.init_balance(10000.0)
        risk = RiskEngine(session)
        execution = ExecutionEngine(wallet, session)

        plan = TradePlan(
            direction=Direction.LONG,
            entry_price=100.0,
            stop_price=90.0,
            take_profit_price=110.0,
            strategy_id="test",
        )
        result = risk.validate(plan, wallet.get_state())
        execution.open_position(result.order_plan, "test", timestamp=1704067200.0)

        close_ts = 1704067500.0  # 5 minutes later
        trade = execution.close_position("TP", 110.0, close_ts)

        assert trade.close_ts == close_ts
        import datetime
        dt = datetime.datetime.fromtimestamp(trade.close_ts, tz=datetime.timezone.utc)
        assert dt.year == 2024


# ===================================================================
# Test 7: Fees with leverage
# ===================================================================
class TestFeesWithLeverage:
    def test_fees_scale_with_notional(self):
        """Fees should be based on notional (not margin)."""
        session = _create_session(capital=20, leverage=40.0, fee_pct=0.04, min_rr=1.0)
        risk = RiskEngine(session)
        wallet_state = WalletState(
            balance_total=10000, balance_available=10000,
            balance_reserved=0, has_open_position=False, updated_at=0,
        )

        plan = TradePlan(
            direction=Direction.LONG,
            entry_price=66000.0,
            stop_price=65000.0,
            take_profit_price=68000.0,
            strategy_id="test",
        )
        result = risk.validate(plan, wallet_state)
        assert result.approved

        # notional = 20 × 40 = 800$
        # fees = 800 × 0.04% × 2 = 0.64$
        expected_fees = 800 * 0.04 * 2 / 100
        assert abs(result.order_plan.fees_estimated - expected_fees) < 0.01


# ===================================================================
# Test 8: profit_factor never infinity
# ===================================================================
class TestProfitFactor:
    def test_profit_factor_capped_when_no_losses(self):
        """profit_factor must not be inf — should be capped at 999.99."""
        from backend.backtest.metrics import compute_metrics
        from backend.backtest.report_models import BacktestTrade, EquityPoint

        # Two winning trades, zero losses
        trades = [
            BacktestTrade(
                trade_id="t1", strategy_id="test", direction="LONG",
                entry_ts=1000, exit_ts=1001, entry_price=100, exit_price=110,
                size_units=1, notional_usd=100, pnl_usd=10, fees_usd=0.04,
            ),
            BacktestTrade(
                trade_id="t2", strategy_id="test", direction="LONG",
                entry_ts=1002, exit_ts=1003, entry_price=100, exit_price=120,
                size_units=1, notional_usd=100, pnl_usd=20, fees_usd=0.04,
            ),
        ]
        curve = [EquityPoint(timestamp=1000, equity=10000, drawdown_pct=0)]
        m = compute_metrics(trades, curve, 10000, 10030, 100, 120, 100, 1.0)

        assert m.profit_factor == 999.99
        assert m.profit_factor != float("inf")
        # Ensure JSON-serializable
        import json
        json.dumps(m.model_dump())

    def test_total_pnl_is_net(self):
        """total_pnl must be net of fees, not gross."""
        from backend.backtest.metrics import compute_metrics
        from backend.backtest.report_models import BacktestTrade, EquityPoint

        trades = [
            BacktestTrade(
                trade_id="t1", strategy_id="test", direction="LONG",
                entry_ts=1000, exit_ts=1001, entry_price=100, exit_price=110,
                size_units=1, notional_usd=100, pnl_usd=10.0, fees_usd=0.50,
            ),
        ]
        curve = [EquityPoint(timestamp=1000, equity=10000, drawdown_pct=0)]
        m = compute_metrics(trades, curve, 10000, 10009.5, 100, 110, 100, 1.0)

        # Net = 10.0 - 0.50 = 9.50 (not 10.0 gross)
        assert m.total_pnl == 9.50


# ===================================================================
# Test 9: REGIME_MAP instance isolation
# ===================================================================
class TestRegimeMapIsolation:
    def test_two_managers_independent_regime_maps(self):
        """Two StrategyManager instances must have independent regime_maps."""
        from backend.strategies.manager import StrategyManager
        from backend.regime.regime_detector import RegimeDetector
        from backend.regime.regime_models import MarketRegime
        from backend.strategies.simple_rsi_strategy import SimpleRSIStrategy

        strat = SimpleRSIStrategy()
        m1 = StrategyManager([strat], RegimeDetector())
        m2 = StrategyManager([strat], RegimeDetector())

        # Modify m1's regime_map
        m1.regime_map[MarketRegime.TRENDING] = "custom_strategy"

        # m2 should be unaffected
        assert m2.regime_map[MarketRegime.TRENDING] == "trend_structure_v1"
        assert m1.regime_map[MarketRegime.TRENDING] == "custom_strategy"
