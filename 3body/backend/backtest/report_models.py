"""Pydantic models for backtest configuration, metrics, and reports."""

from typing import Optional

from pydantic import BaseModel


class BacktestConfig(BaseModel):
    """Complete frozen config snapshot for a backtest run."""

    # Run parameters
    csv_path: str
    start_ts: Optional[int] = None
    end_ts: Optional[int] = None
    mode: str = "single"  # "single" | "walk_forward" (future)

    # Wallet
    initial_balance: float
    symbol: str = "BTCUSDT"
    timeframe: str = "5m"

    # Risk settings
    capital_per_trade: float
    fee_rate_pct: float
    slippage_pct: float = 0.0
    min_rr: float
    leverage: float
    cooldown_bars: int

    # Regime thresholds
    regime_adx_trend_threshold: float = 25.0
    regime_adx_weak_threshold: float = 20.0
    regime_atr_high_percentile: float = 70.0
    regime_atr_low_percentile: float = 30.0
    regime_bb_wide_threshold: float = 0.02

    # TrendFollowing parameters
    tf_adx_min: float = 20.0
    tf_atr_sl_mult: float = 2.0
    tf_atr_tp_mult: float = 3.0
    tf_pullback_tolerance: float = 0.002

    # MeanReversion parameters
    mr_rsi_oversold: float = 35.0
    mr_rsi_overbought: float = 65.0
    mr_atr_sl_mult: float = 1.0
    mr_bb_proximity: float = 0.001

    # BreakoutVolatility parameters
    bv_atr_sl_mult: float = 1.5
    bv_atr_tp_mult: float = 2.5
    bv_compression_mode: str = "bb_inside_kc"
    bv_compression_lookback: int = 5

    # Quant Engine V1
    enable_structure_engine: bool = False
    htf_alignment_required: bool = False
    max_trades_per_day: int = 5
    context_filter_enabled: bool = False

    # Trailing Stop
    trailing_stop_enabled: bool = False
    trailing_atr_trigger: float = 1.0
    trailing_atr_distance: float = 0.5
    breakeven_atr_trigger: float = 1.0

    # Trend Structure V1
    ts_atr_sl_mult: float = 1.5
    ts_atr_tp_mult: float = 3.0

    # Regime → Strategy mapping
    regime_map: dict[str, str] = {
        "TRENDING": "trend_following_v1",
        "RANGING": "mean_reversion_v1",
        "HIGH_VOL": "breakout_vol_v1",
        "LOW_VOL": "mean_reversion_v1",
    }

    # Settings version hash (tracks which settings produced this run)
    settings_version: Optional[str] = None

    # Walk-forward (future — ignored when mode="single")
    wf_train_bars: Optional[int] = None
    wf_test_bars: Optional[int] = None
    wf_step_bars: Optional[int] = None


class EquityPoint(BaseModel):
    timestamp: int
    equity: float
    drawdown_pct: float


class BacktestMetrics(BaseModel):
    total_trades: int
    winning_trades: int
    losing_trades: int
    win_rate: float
    profit_factor: float
    expectancy: float
    sharpe_ratio: Optional[float] = None
    max_drawdown_pct: float
    max_drawdown_usd: float
    total_pnl: float
    total_fees: float
    start_balance: float
    end_balance: float
    return_pct: float
    buy_and_hold_return_pct: float
    buy_and_hold_pnl: float
    total_bars: int
    duration_hours: float

    # Advanced metrics
    avg_winner: Optional[float] = None
    avg_loser: Optional[float] = None
    max_consecutive_losses: int = 0
    avg_bars_in_trade: Optional[float] = None
    regime_distribution: dict[str, float] = {}
    settings_version: Optional[str] = None

    # Quant Engine V1 metrics
    sortino_ratio: Optional[float] = None
    calmar_ratio: Optional[float] = None
    trades_per_day_avg: Optional[float] = None
    expectancy_per_regime: dict[str, float] = {}
    r_multiple_distribution: list[float] = []


class StrategyBreakdown(BaseModel):
    strategy_id: str
    is_active: bool
    total_trades: int
    winning_trades: int
    losing_trades: int
    win_rate: float
    total_pnl: float
    avg_pnl: float
    best_trade: float
    worst_trade: float


class BacktestTrade(BaseModel):
    """Trade record returned by the backtest API."""
    trade_id: str
    strategy_id: str
    regime: Optional[str] = None
    direction: str
    entry_ts: Optional[float] = None
    exit_ts: Optional[float] = None
    entry_price: Optional[float] = None
    exit_price: Optional[float] = None
    size_units: Optional[float] = None
    notional_usd: Optional[float] = None
    pnl_usd: Optional[float] = None
    fees_usd: Optional[float] = None
    stop_price: Optional[float] = None
    close_reason: Optional[str] = None


class InstrumentationStats(BaseModel):
    """Pipeline debug stats collected during backtest."""
    # Per-strategy signal counts
    signals_generated: dict[str, int] = {}
    signals_approved: dict[str, int] = {}
    signals_rejected: dict[str, int] = {}
    trades_opened_active: dict[str, int] = {}
    trades_opened_shadow: dict[str, int] = {}

    # Breakout-specific
    compression_true_count: int = 0
    breakout_up_count: int = 0
    breakout_down_count: int = 0

    # Rejection reasons (top reasons across all strategies)
    rejection_reasons: dict[str, int] = {}


class BacktestReport(BaseModel):
    """Full backtest report assembled from DB."""
    id: str
    config: BacktestConfig
    metrics: Optional[BacktestMetrics] = None
    equity_curve: list[EquityPoint] = []
    strategy_breakdown: list[StrategyBreakdown] = []
    regime_history: list[dict] = []
    instrumentation: Optional[InstrumentationStats] = None
    status: str = "running"
    error: Optional[str] = None
