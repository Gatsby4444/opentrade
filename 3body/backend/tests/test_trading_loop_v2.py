"""Tests for TradingLoop V2 with StrategyManager + shadow engines."""

import asyncio
import pytest
from unittest.mock import MagicMock, patch
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.db.models import Base, WalletStateRow, WalletTransactionRow, RiskSettingsRow, TradeRecordRow, ShadowTradeRecordRow
from backend.wallet.wallet_engine import WalletEngine
from backend.risk.risk_engine import RiskEngine
from backend.execution.execution_engine import ExecutionEngine
from backend.execution.shadow_engine import ShadowExecutionEngine
from backend.regime.regime_detector import RegimeDetector
from backend.regime.regime_models import MarketRegime
from backend.strategies.trend_following import TrendFollowingStrategy
from backend.strategies.mean_reversion import MeanReversionStrategy
from backend.strategies.breakout_volatility import BreakoutVolatilityStrategy
from backend.strategies.manager import StrategyManager
from backend.core.trading_loop import TradingLoop
from backend.models.market_state import (
    MarketState, TrendData, VolatilityData, MomentumData, StructureData, VolumeData,
)
from backend.models.risk_models import Direction


# Use a test-specific regime map that matches the 3 strategies we register
_TEST_REGIME_MAP = {
    MarketRegime.TRENDING: "trend_following_v1",
    MarketRegime.RANGING: "mean_reversion_v1",
    MarketRegime.HIGH_VOL: "breakout_vol_v1",
    MarketRegime.LOW_VOL: "mean_reversion_v1",
}


@pytest.fixture
def session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    s = Session()
    # Seed risk settings with min_rr=1.0 to allow test R:R ratios
    s.add(RiskSettingsRow(
        capital_per_trade_usd=100,
        fee_rate_percent=0.04,
        slippage_percent=0.01,
        min_rr=1.0,
        max_one_position=True,
        allow_trade_if_profit_gt_fees=True,
        leverage=10,
    ))
    s.commit()
    return s


@pytest.fixture
def setup(session):
    wallet = WalletEngine(session)
    wallet.init_balance(1000)
    risk = RiskEngine(session)
    execution = ExecutionEngine(wallet, session)

    strategies = [
        TrendFollowingStrategy(),
        MeanReversionStrategy(),
        BreakoutVolatilityStrategy(),
    ]
    manager = StrategyManager(strategies, RegimeDetector(), regime_map=_TEST_REGIME_MAP)
    shadow_engines = {
        s.strategy_id: ShadowExecutionEngine(s.strategy_id, session)
        for s in strategies
    }
    loop = TradingLoop(manager, risk, execution, wallet, shadow_engines)
    return loop, execution, wallet, shadow_engines


def _make_trending_pullback_state():
    """Market state that triggers TrendFollowing LONG signal."""
    return MarketState(
        symbol="BTCUSDT", timeframe="5m", timestamp=1700000000, last_price=50060,
        trend=TrendData(adx=30, ema20=50050, ema50=49900, ema200_slope=0.001),
        volatility=VolatilityData(atr=200, atr_percentile=50, bb_bandwidth=0.02,
                                  bb_upper=50300, bb_mid=50000, bb_lower=49700),
        momentum=MomentumData(rsi14=50),
        volume=VolumeData(relative_volume=1.5),
        structure=StructureData(breakout_up=False, breakout_down=False),
        trend_direction="bullish", trend_strength="strong",
    )


def _stabilize_regime(loop, state, n=3):
    """Evaluate n times to pass regime hysteresis."""
    for _ in range(n):
        asyncio.run(loop.on_candle_close(state))


def test_active_strategy_opens_real_position(setup):
    loop, execution, wallet, shadows = setup
    state = _make_trending_pullback_state()

    # Need multiple candles for regime hysteresis
    _stabilize_regime(loop, state)

    assert execution.has_position()
    ws = wallet.get_state()
    assert ws.has_open_position
    assert ws.balance_reserved > 0


def test_shadow_strategy_opens_without_wallet(setup):
    """Shadow engines should open positions but NOT affect wallet beyond active."""
    loop, execution, wallet, shadows = setup

    # Use a state that triggers mean_reversion (RSI<35 + BB lower)
    # but regime is TRENDING so mean_reversion runs in shadow
    state = MarketState(
        symbol="BTCUSDT", timeframe="5m", timestamp=1700000000, last_price=49700,
        trend=TrendData(adx=30, ema20=50050, ema50=49900, ema200_slope=0.001),
        volatility=VolatilityData(atr=200, atr_percentile=50, bb_bandwidth=0.02,
                                  bb_upper=50300, bb_mid=50000, bb_lower=49700),
        momentum=MomentumData(rsi14=28),
        volume=VolumeData(relative_volume=1.5),
        structure=StructureData(breakout_up=False, breakout_down=False),
        trend_direction="bullish", trend_strength="strong",
    )

    _stabilize_regime(loop, state)

    # MeanReversion should have a shadow position
    mr_shadow = shadows["mean_reversion_v1"]
    assert mr_shadow.has_position()


def test_tick_forwards_to_all_engines(setup):
    loop, execution, wallet, shadows = setup
    state = _make_trending_pullback_state()

    _stabilize_regime(loop, state)

    # Tick that doesn't trigger anything
    loop.on_tick(50050, 1700000010.0)
    assert execution.has_position()


def test_tick_closes_active_on_sl(setup):
    loop, execution, wallet, shadows = setup
    state = _make_trending_pullback_state()

    _stabilize_regime(loop, state)
    assert execution.has_position()

    # Tick hits SL (entry ~50060, SL = 50060 - 200*2 = 49660)
    loop.on_tick(49660, 1700000020.0)
    assert not execution.has_position()
