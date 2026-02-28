"""Tests for SimpleRSIStrategy."""

import pytest

from backend.models.market_state import (
    MarketState, TrendData, VolatilityData, MomentumData, VolumeData, StructureData,
)
from backend.models.risk_models import Direction
from backend.strategies.simple_rsi_strategy import SimpleRSIStrategy


@pytest.fixture
def strategy():
    return SimpleRSIStrategy()


def _make_state(rsi=50.0, atr=500.0, price=50000.0):
    """Build a minimal MarketState with given RSI/ATR/price."""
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


def test_long_signal_when_rsi_below_30(strategy):
    state = _make_state(rsi=25, atr=500, price=50000)
    plan = strategy.generate(state)

    assert plan is not None
    assert plan.direction == Direction.LONG
    assert plan.entry_price == 50000
    assert plan.stop_price == pytest.approx(50000 - 500 * 1.5)  # 49250
    assert plan.take_profit_price == pytest.approx(50000 + 500 * 2.0)  # 51000
    assert plan.strategy_id == "simple_rsi_v1"
    assert plan.timeframe == "5m"


def test_short_signal_when_rsi_above_70(strategy):
    state = _make_state(rsi=75, atr=500, price=50000)
    plan = strategy.generate(state)

    assert plan is not None
    assert plan.direction == Direction.SHORT
    assert plan.entry_price == 50000
    assert plan.stop_price == pytest.approx(50000 + 500 * 1.5)  # 50750
    assert plan.take_profit_price == pytest.approx(50000 - 500 * 2.0)  # 49000


def test_no_signal_when_rsi_neutral(strategy):
    state = _make_state(rsi=50)
    assert strategy.generate(state) is None


def test_no_signal_when_rsi_none(strategy):
    state = _make_state(rsi=None)
    assert strategy.generate(state) is None


def test_no_signal_when_atr_none(strategy):
    state = _make_state(atr=None)
    assert strategy.generate(state) is None
