"""3body Trading Engine — FastAPI application entry point."""

import asyncio
import logging
import time

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.config import SYMBOL, TIMEFRAMES
from backend.data.market_cache import MarketCache
from backend.data.binance_stream import BinanceStream
from backend.indicators.indicator_engine import compute_market_state
from backend.indicators.volatility_engine import compute_vol_condition
from backend.structure.structure_engine import detect_structure
from backend.models.market_state import MarketState
from backend.models.mtf_models import MultiTimeframeContext
from backend.db.database import init_db, get_session
from backend.wallet.wallet_engine import WalletEngine
from backend.risk.risk_engine import RiskEngine
from backend.execution.execution_engine import ExecutionEngine
from backend.execution.shadow_engine import ShadowExecutionEngine
from backend.execution.trailing_stop import TrailingStopManager
from backend.regime.regime_detector import RegimeDetector
from backend.strategies.trend_following import TrendFollowingStrategy
from backend.strategies.mean_reversion import MeanReversionStrategy
from backend.strategies.breakout_volatility import BreakoutVolatilityStrategy
from backend.strategies.trend_structure import TrendStructureStrategy
from backend.strategies.manager import StrategyManager
from backend.filters.context_filter import ContextFilter
from backend.filters.trade_limiter import TradeLimiter
from backend.core.trading_loop import TradingLoop
from backend.api.routes import (
    router, init_routes, broadcast_state_update,
    load_settings_cache, apply_settings_to_engines,
)
from backend.backtest.backtest_routes import router as backtest_router, init_backtest_routes

# ------------------------------------------------------------------
# Logging
# ------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("3body")

# ------------------------------------------------------------------
# App
# ------------------------------------------------------------------
app = FastAPI(title="3body Trading Engine", version="0.8.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ------------------------------------------------------------------
# Shared state
# ------------------------------------------------------------------
market_cache = MarketCache()
market_states: dict[str, MarketState] = {}
binance_stream: BinanceStream | None = None
wallet_engine: WalletEngine | None = None
risk_engine: RiskEngine | None = None
execution_engine: ExecutionEngine | None = None
trading_loop: TradingLoop | None = None
strategy_manager: StrategyManager | None = None
shadow_engines: dict[str, ShadowExecutionEngine] = {}
trailing_manager: TrailingStopManager | None = None
context_filter: ContextFilter | None = None
trade_limiter: TradeLimiter | None = None


def _build_mtf_context(market_state_5m: MarketState) -> MultiTimeframeContext:
    """Build MultiTimeframeContext from cached market states and dataframes."""
    ms_15m = market_states.get("15m")
    ms_1h = market_states.get("1h")

    df_5m = market_cache.get_dataframe("5m")
    structure_5m = detect_structure(df_5m) if len(df_5m) > 10 else None

    df_15m = market_cache.get_dataframe("15m")
    structure_15m = detect_structure(df_15m) if len(df_15m) > 10 else None

    df_1h = market_cache.get_dataframe("1h")
    structure_1h = detect_structure(df_1h) if len(df_1h) > 10 else None

    vol_5m = compute_vol_condition(df_5m) if len(df_5m) > 30 else None

    return MultiTimeframeContext(
        tf_5m=market_state_5m,
        tf_15m=ms_15m,
        tf_1h=ms_1h,
        structure_5m=structure_5m,
        structure_15m=structure_15m,
        structure_1h=structure_1h,
        vol_condition_5m=vol_5m,
    )


# ------------------------------------------------------------------
# Candle closed callback
# ------------------------------------------------------------------
async def on_candle_closed(timeframe: str):
    """Triggered when a candle closes — recompute indicators + feed trading loop."""
    df = market_cache.get_dataframe(timeframe)
    state = compute_market_state(df, SYMBOL, timeframe)
    if state:
        market_states[timeframe] = state
        logger.info(
            "Indicators updated: %s %s | price=%.2f | trend=%s/%s | vol=%s",
            SYMBOL,
            timeframe,
            state.last_price,
            state.trend_direction,
            state.trend_strength,
            state.volatility_state,
        )
        await broadcast_state_update(timeframe, state)

        # Feed 5m candle closes to the trading loop with MTF context
        if timeframe == "5m" and trading_loop:
            mtf_context = _build_mtf_context(state)
            await trading_loop.on_candle_close(state, mtf_context=mtf_context)


# ------------------------------------------------------------------
# Tick callback for SL/TP monitoring
# ------------------------------------------------------------------
def on_tick(price: float, timestamp: float):
    """Called on every ticker update — forward to trading loop."""
    if trading_loop:
        trading_loop.on_tick(price, timestamp)


# ------------------------------------------------------------------
# Lifecycle
# ------------------------------------------------------------------
@app.on_event("startup")
async def startup():
    global binance_stream, wallet_engine, risk_engine
    global execution_engine, trading_loop, strategy_manager, shadow_engines
    global trailing_manager, context_filter, trade_limiter

    logger.info("Starting 3body Trading Engine…")
    start_time = time.time()

    # 1. Initialize database
    init_db()
    db_session = get_session()
    wallet_engine = WalletEngine(db_session)
    risk_engine = RiskEngine(db_session)
    logger.info("Database, wallet, and risk engine initialized")

    # 2. Initialize trailing stop manager
    trailing_manager = TrailingStopManager()

    # 3. Initialize execution engine with trailing stop
    execution_engine = ExecutionEngine(wallet_engine, db_session)
    execution_engine._trailing_manager = trailing_manager

    # 4. Initialize regime detector + ALL strategies + manager
    regime_detector = RegimeDetector()
    strategies = [
        TrendFollowingStrategy(),
        MeanReversionStrategy(),
        BreakoutVolatilityStrategy(),
        TrendStructureStrategy(),
    ]
    strategy_manager = StrategyManager(strategies, regime_detector)
    logger.info(
        "Strategy manager initialized with %d strategies: %s",
        len(strategies),
        [s.strategy_id for s in strategies],
    )

    # 5. Initialize shadow engines (one per strategy) with trailing stop
    shadow_engines = {
        s.strategy_id: ShadowExecutionEngine(s.strategy_id, db_session)
        for s in strategies
    }
    for se in shadow_engines.values():
        se._trailing_manager = trailing_manager
    logger.info("Shadow engines initialized: %s", list(shadow_engines.keys()))

    # 6. Initialize context filter and trade limiter
    context_filter = ContextFilter()
    trade_limiter = TradeLimiter()

    # 7. Initialize trading loop with all components
    trading_loop = TradingLoop(
        manager=strategy_manager,
        risk_engine=risk_engine,
        execution_engine=execution_engine,
        wallet_engine=wallet_engine,
        shadow_engines=shadow_engines,
        context_filter=context_filter,
        trade_limiter=trade_limiter,
    )
    logger.info("Trading loop initialized (regime + trailing + filters + limiter)")

    # 8. Load historical candles
    await market_cache.init_from_rest()

    # 9. Compute initial indicators
    for tf in TIMEFRAMES:
        df = market_cache.get_dataframe(tf)
        state = compute_market_state(df, SYMBOL, tf)
        if state:
            market_states[tf] = state
            logger.info("Initial indicators computed for %s", tf)

    # 10. Init backtest routes
    init_backtest_routes(get_session)

    # 11. Init routes with shared state (including new components)
    init_routes(
        market_cache, None, market_states, start_time,
        wallet_engine, risk_engine, execution_engine,
        strategy_manager, shadow_engines,
        db_session_factory=get_session,
        trailing_manager=trailing_manager,
        context_filter=context_filter,
        trade_limiter=trade_limiter,
    )

    # 12. Load strategy settings and apply to ALL components
    settings = load_settings_cache()
    apply_settings_to_engines(settings)
    logger.info("Strategy settings loaded (version %s)", settings.version_hash())

    # 13. Start Binance stream with both callbacks
    binance_stream = BinanceStream(
        market_cache,
        on_candle_closed=on_candle_closed,
        on_tick=on_tick,
    )
    init_routes(
        market_cache, binance_stream, market_states, start_time,
        wallet_engine, risk_engine, execution_engine,
        strategy_manager, shadow_engines,
        db_session_factory=get_session,
        trailing_manager=trailing_manager,
        context_filter=context_filter,
        trade_limiter=trade_limiter,
    )
    await binance_stream.start()

    logger.info("3body Trading Engine ready — version 0.8.0")


@app.on_event("shutdown")
async def shutdown():
    logger.info("Shutting down…")
    if binance_stream:
        await binance_stream.stop()


# ------------------------------------------------------------------
# Routes
# ------------------------------------------------------------------
app.include_router(router)
app.include_router(backtest_router)
