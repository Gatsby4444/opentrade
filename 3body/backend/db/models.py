"""SQLAlchemy table models."""

import time

from sqlalchemy import (
    Column, Integer, Float, String, Boolean, Text, Index,
)
from sqlalchemy.orm import declarative_base

Base = declarative_base()


class WalletStateRow(Base):
    __tablename__ = "wallet_state"

    id = Column(Integer, primary_key=True, default=1)
    balance_total = Column(Float, nullable=False, default=0.0)
    balance_available = Column(Float, nullable=False, default=0.0)
    balance_reserved = Column(Float, nullable=False, default=0.0)
    has_open_position = Column(Boolean, nullable=False, default=False)
    updated_at = Column(Float, nullable=False, default=time.time)


class WalletTransactionRow(Base):
    __tablename__ = "wallet_transactions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    timestamp = Column(Float, nullable=False, default=time.time)
    tx_type = Column(String(20), nullable=False)  # DEPOSIT, WITHDRAW, FEE, OPEN, CLOSE, PNL
    amount = Column(Float, nullable=False)
    balance_after = Column(Float, nullable=False)
    currency = Column(String(10), nullable=False, default="USD")
    note = Column(String(500), nullable=True)
    meta_json = Column(Text, nullable=True)


class RiskSettingsRow(Base):
    __tablename__ = "risk_settings"

    id = Column(Integer, primary_key=True, default=1)
    capital_per_trade_usd = Column(Float, nullable=False, default=100.0)
    fee_rate_percent = Column(Float, nullable=False, default=0.04)
    slippage_percent = Column(Float, nullable=False, default=0.01)
    min_rr = Column(Float, nullable=False, default=1.5)
    max_one_position = Column(Boolean, nullable=False, default=True)
    allow_trade_if_profit_gt_fees = Column(Boolean, nullable=False, default=True)
    leverage = Column(Float, nullable=False, default=1.0)
    updated_at = Column(Float, nullable=False, default=time.time)


class TradeRecordRow(Base):
    """Trade records for the Execution Engine."""
    __tablename__ = "trade_records"

    id = Column(Integer, primary_key=True, autoincrement=True)
    trade_id = Column(String(36), nullable=False, unique=True)
    open_ts = Column(Float, nullable=True)
    close_ts = Column(Float, nullable=True)
    direction = Column(String(5), nullable=False)  # LONG / SHORT
    entry_price = Column(Float, nullable=True)
    exit_price = Column(Float, nullable=True)
    size_units = Column(Float, nullable=True)
    notional_usd = Column(Float, nullable=True)
    pnl_usd = Column(Float, nullable=True)
    fees_usd = Column(Float, nullable=True)
    stop_price = Column(Float, nullable=True)
    close_reason = Column(String(20), nullable=True)  # TP, SL, MANUAL
    strategy_id = Column(String(50), nullable=True)
    meta_json = Column(Text, nullable=True)


class ShadowTradeRecordRow(Base):
    """Shadow trade records — paper trades from non-active strategies."""
    __tablename__ = "shadow_trade_records"

    id = Column(Integer, primary_key=True, autoincrement=True)
    trade_id = Column(String(36), nullable=False, unique=True)
    open_ts = Column(Float, nullable=True)
    close_ts = Column(Float, nullable=True)
    direction = Column(String(5), nullable=False)
    entry_price = Column(Float, nullable=True)
    exit_price = Column(Float, nullable=True)
    size_units = Column(Float, nullable=True)
    notional_usd = Column(Float, nullable=True)
    pnl_usd = Column(Float, nullable=True)
    fees_usd = Column(Float, nullable=True)
    stop_price = Column(Float, nullable=True)
    close_reason = Column(String(20), nullable=True)
    strategy_id = Column(String(50), nullable=False)
    meta_json = Column(Text, nullable=True)


# ---------------------------------------------------------------------------
# Backtest persistence tables
# ---------------------------------------------------------------------------

class StrategySettingsRow(Base):
    """Persistent strategy & regime parameters — editable via Settings tab."""
    __tablename__ = "strategy_settings"

    id = Column(Integer, primary_key=True, default=1)

    # Regime detection thresholds
    regime_adx_trend = Column(Float, nullable=False, default=25.0)
    regime_adx_weak = Column(Float, nullable=False, default=20.0)
    regime_atr_high_pct = Column(Float, nullable=False, default=70.0)
    regime_atr_low_pct = Column(Float, nullable=False, default=30.0)
    regime_bb_wide = Column(Float, nullable=False, default=0.02)

    # Trend Following
    tf_adx_min = Column(Float, nullable=False, default=20.0)
    tf_atr_sl_mult = Column(Float, nullable=False, default=2.0)
    tf_atr_tp_mult = Column(Float, nullable=False, default=3.0)
    tf_pullback_tolerance = Column(Float, nullable=False, default=0.002)

    # Mean Reversion
    mr_rsi_oversold = Column(Float, nullable=False, default=35.0)
    mr_rsi_overbought = Column(Float, nullable=False, default=65.0)
    mr_atr_sl_mult = Column(Float, nullable=False, default=1.0)
    mr_bb_proximity = Column(Float, nullable=False, default=0.001)

    # Breakout Volatility
    bv_atr_sl_mult = Column(Float, nullable=False, default=1.5)
    bv_atr_tp_mult = Column(Float, nullable=False, default=2.5)
    bv_compression_mode = Column(String(30), nullable=False, default="bb_inside_kc")
    bv_compression_lookback = Column(Integer, nullable=False, default=5)

    # Trading
    cooldown_bars = Column(Integer, nullable=False, default=1)

    # Quant Engine V1
    enable_structure_engine = Column(Boolean, nullable=False, default=False)
    htf_alignment_required = Column(Boolean, nullable=False, default=False)
    max_trades_per_day = Column(Integer, nullable=False, default=5)
    context_filter_enabled = Column(Boolean, nullable=False, default=False)

    # Trailing Stop
    trailing_stop_enabled = Column(Boolean, nullable=False, default=False)
    trailing_atr_trigger = Column(Float, nullable=False, default=1.0)
    trailing_atr_distance = Column(Float, nullable=False, default=0.5)
    breakeven_atr_trigger = Column(Float, nullable=False, default=1.0)

    # Trend Structure V1
    ts_atr_sl_mult = Column(Float, nullable=False, default=1.5)
    ts_atr_tp_mult = Column(Float, nullable=False, default=3.0)

    updated_at = Column(Float, nullable=False, default=time.time)


class BacktestRunRow(Base):
    """Persisted backtest run metadata and results."""
    __tablename__ = "backtest_runs"

    id = Column(String(36), primary_key=True)
    created_at = Column(Float, nullable=False)
    status = Column(String(20), nullable=False, default="running")
    config_json = Column(Text, nullable=False)
    metrics_json = Column(Text, nullable=True)
    equity_json = Column(Text, nullable=True)
    regime_json = Column(Text, nullable=True)
    instrumentation_json = Column(Text, nullable=True)
    start_ts = Column(Integer, nullable=True)
    end_ts = Column(Integer, nullable=True)
    symbol = Column(String(20), nullable=False, default="BTCUSDT")
    timeframe = Column(String(10), nullable=False, default="5m")
    error = Column(Text, nullable=True)


class BacktestTradeRow(Base):
    """Active trades produced by a backtest run."""
    __tablename__ = "backtest_trades"
    __table_args__ = (Index("ix_bt_trades_run_id", "run_id"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    run_id = Column(String(36), nullable=False)
    trade_id = Column(String(36), nullable=False)
    strategy_id = Column(String(50), nullable=False)
    regime = Column(String(20), nullable=True)
    direction = Column(String(5), nullable=False)
    entry_ts = Column(Float, nullable=True)
    exit_ts = Column(Float, nullable=True)
    entry_price = Column(Float, nullable=True)
    exit_price = Column(Float, nullable=True)
    size_units = Column(Float, nullable=True)
    notional_usd = Column(Float, nullable=True)
    pnl_usd = Column(Float, nullable=True)
    fees_usd = Column(Float, nullable=True)
    stop_price = Column(Float, nullable=True)
    close_reason = Column(String(20), nullable=True)


class BacktestShadowTradeRow(Base):
    """Shadow trades produced by a backtest run."""
    __tablename__ = "backtest_shadow_trades"
    __table_args__ = (Index("ix_bt_shadow_trades_run_id", "run_id"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    run_id = Column(String(36), nullable=False)
    trade_id = Column(String(36), nullable=False)
    strategy_id = Column(String(50), nullable=False)
    regime = Column(String(20), nullable=True)
    direction = Column(String(5), nullable=False)
    entry_ts = Column(Float, nullable=True)
    exit_ts = Column(Float, nullable=True)
    entry_price = Column(Float, nullable=True)
    exit_price = Column(Float, nullable=True)
    size_units = Column(Float, nullable=True)
    notional_usd = Column(Float, nullable=True)
    pnl_usd = Column(Float, nullable=True)
    fees_usd = Column(Float, nullable=True)
    stop_price = Column(Float, nullable=True)
    close_reason = Column(String(20), nullable=True)
