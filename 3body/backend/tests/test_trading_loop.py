"""Tests for TradingLoop — full pipeline integration with Manager."""

import pytest
import asyncio
import time
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.db.models import Base, RiskSettingsRow
from backend.models.market_state import (
    MarketState, TrendData, VolatilityData, MomentumData, VolumeData, StructureData,
)
from backend.wallet.wallet_engine import WalletEngine
from backend.risk.risk_engine import RiskEngine
from backend.execution.execution_engine import ExecutionEngine
from backend.strategies.simple_rsi_strategy import SimpleRSIStrategy
from backend.strategies.manager import StrategyManager
from backend.regime.regime_detector import RegimeDetector
from backend.regime.regime_models import MarketRegime
from backend.core.trading_loop import TradingLoop


@pytest.fixture
def session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    s = Session()
    s.add(RiskSettingsRow(
        capital_per_trade_usd=100,
        fee_rate_percent=0.04,
        slippage_percent=0.01,
        min_rr=1.0,
        max_one_position=True,
        allow_trade_if_profit_gt_fees=True,
        leverage=1.0,
    ))
    s.commit()
    return s


@pytest.fixture
def wallet(session):
    w = WalletEngine(session)
    w.init_balance(10000)
    return w


@pytest.fixture
def risk(session):
    return RiskEngine(session)


@pytest.fixture
def execution(wallet, session):
    return ExecutionEngine(wallet, session)


@pytest.fixture
def loop(wallet, risk, execution):
    strategy = SimpleRSIStrategy()
    all_rsi_map = {
        MarketRegime.TRENDING: "simple_rsi_v1",
        MarketRegime.RANGING: "simple_rsi_v1",
        MarketRegime.HIGH_VOL: "simple_rsi_v1",
        MarketRegime.LOW_VOL: "simple_rsi_v1",
    }
    manager = StrategyManager([strategy], RegimeDetector(), regime_map=all_rsi_map)
    return TradingLoop(manager, risk, execution, wallet)


def _make_state(rsi=50.0, atr=500.0, price=50000.0):
    return MarketState(
        symbol="BTCUSDT",
        timeframe="5m",
        timestamp=1000000,
        last_price=price,
        trend=TrendData(),
        volatility=VolatilityData(atr=atr),
        momentum=MomentumData(rsi14=rsi),
        volume=VolumeData(),
        structure=StructureData(),
        trend_direction="neutral",
        trend_strength="weak",
        volatility_state="normal",
        compression_state="none",
        volume_state="normal",
    )


def test_full_pipeline_signal_to_open(loop, execution):
    """RSI < 30 → signal → risk approved → position opened."""
    state = _make_state(rsi=25, atr=500, price=50000)
    asyncio.run(loop.on_candle_close(state))

    assert execution.has_position()
    assert execution.position.direction.value == "LONG"
    assert execution.position.entry_price == 50000


def test_no_signal_no_trade(loop, execution):
    """RSI neutral → no signal → no position."""
    state = _make_state(rsi=50)
    asyncio.run(loop.on_candle_close(state))

    assert not execution.has_position()


def test_rejected_by_risk_no_trade(loop, execution, risk):
    """Signal generated but risk rejects (min_rr set very high)."""
    from backend.models.risk_models import RiskSettingsUpdate
    risk.update_settings(RiskSettingsUpdate(min_rr=100.0))

    state = _make_state(rsi=25, atr=500, price=50000)
    asyncio.run(loop.on_candle_close(state))

    assert not execution.has_position()


def test_skip_if_position_open(loop, execution):
    """Second candle close should not open another position."""
    state = _make_state(rsi=25, atr=500, price=50000)
    asyncio.run(loop.on_candle_close(state))
    assert execution.has_position()

    # Second candle — should skip
    state2 = _make_state(rsi=20, atr=500, price=49500)
    asyncio.run(loop.on_candle_close(state2))

    # Still only one position
    assert execution.has_position()
    assert execution.position.entry_price == 50000  # first one


def test_tick_closes_on_sl(loop, execution):
    """Open position then tick at SL → position closed."""
    state = _make_state(rsi=25, atr=500, price=50000)
    asyncio.run(loop.on_candle_close(state))
    assert execution.has_position()

    # Tick at SL level (50000 - 500*1.5 = 49250)
    loop.on_tick(49250, time.time())

    assert not execution.has_position()
    trades = execution.get_recent_trades()
    assert len(trades) == 1
    assert trades[0].close_reason == "SL"


def test_cooldown_after_close(loop, execution):
    """After SL close, cooldown prevents immediate re-entry."""
    state = _make_state(rsi=25, atr=500, price=50000)
    asyncio.run(loop.on_candle_close(state))
    assert execution.has_position()

    # Close on SL
    loop.on_tick(49250, time.time())
    assert not execution.has_position()
    assert loop._cooldown_bars == 1  # MIN_BARS_BETWEEN_TRADES=1

    # Next candle — should skip due to cooldown
    state2 = _make_state(rsi=25, atr=500, price=49000)
    asyncio.run(loop.on_candle_close(state2))
    assert not execution.has_position()
    assert loop._cooldown_bars == 0  # decremented

    # Candle after cooldown — should open
    state3 = _make_state(rsi=25, atr=500, price=48500)
    asyncio.run(loop.on_candle_close(state3))
    assert execution.has_position()
