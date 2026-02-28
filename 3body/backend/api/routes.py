"""FastAPI routes — REST endpoints and WebSocket for the dashboard."""

import asyncio
import logging
import time

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Query, HTTPException

from backend.config import SYMBOL, TIMEFRAMES, TICKER_BROADCAST_INTERVAL
from backend.models.wallet_models import (
    WalletInitRequest,
    WalletDepositRequest,
    WalletWithdrawRequest,
)
from backend.models.risk_models import RiskSettingsUpdate, TradePlan
from backend.models.strategy_settings_models import (
    StrategySettings,
    StrategySettingsUpdate,
)
from backend.db.models import TradeRecordRow, ShadowTradeRecordRow, StrategySettingsRow

logger = logging.getLogger(__name__)

router = APIRouter()

# These will be injected from main.py at startup
_market_cache = None
_binance_stream = None
_market_states: dict = {}  # timeframe -> MarketState (last computed)
_start_time: float = 0.0
_wallet_engine = None
_risk_engine = None
_execution_engine = None
_strategy_manager = None
_shadow_engines: dict = {}
_db_session_factory = None
_trailing_manager = None
_context_filter = None
_trade_limiter = None

# In-memory settings cache — updated on PUT, never re-read from DB per candle
_settings_cache: StrategySettings | None = None


def init_routes(
    market_cache,
    binance_stream,
    market_states,
    start_time,
    wallet_engine=None,
    risk_engine=None,
    execution_engine=None,
    strategy_manager=None,
    shadow_engines=None,
    db_session_factory=None,
    trailing_manager=None,
    context_filter=None,
    trade_limiter=None,
):
    global _market_cache, _binance_stream, _market_states, _start_time
    global _wallet_engine, _risk_engine, _execution_engine
    global _strategy_manager, _shadow_engines, _db_session_factory
    global _trailing_manager, _context_filter, _trade_limiter
    _market_cache = market_cache
    _binance_stream = binance_stream
    _market_states = market_states
    _start_time = start_time
    if wallet_engine is not None:
        _wallet_engine = wallet_engine
    if risk_engine is not None:
        _risk_engine = risk_engine
    if execution_engine is not None:
        _execution_engine = execution_engine
    if strategy_manager is not None:
        _strategy_manager = strategy_manager
    if shadow_engines is not None:
        _shadow_engines = shadow_engines
    if db_session_factory is not None:
        _db_session_factory = db_session_factory
    if trailing_manager is not None:
        _trailing_manager = trailing_manager
    if context_filter is not None:
        _context_filter = context_filter
    if trade_limiter is not None:
        _trade_limiter = trade_limiter


def load_settings_cache() -> StrategySettings:
    """Load strategy settings from DB into the in-memory cache.

    Called once at startup and on PUT /strategy-settings.
    """
    global _settings_cache
    session = _db_session_factory()
    try:
        row = session.query(StrategySettingsRow).first()
        if row is None:
            _settings_cache = StrategySettings()
        else:
            _settings_cache = StrategySettings(
                regime_adx_trend=row.regime_adx_trend,
                regime_adx_weak=row.regime_adx_weak,
                regime_atr_high_pct=row.regime_atr_high_pct,
                regime_atr_low_pct=row.regime_atr_low_pct,
                regime_bb_wide=row.regime_bb_wide,
                tf_adx_min=row.tf_adx_min,
                tf_atr_sl_mult=row.tf_atr_sl_mult,
                tf_atr_tp_mult=row.tf_atr_tp_mult,
                tf_pullback_tolerance=row.tf_pullback_tolerance,
                mr_rsi_oversold=row.mr_rsi_oversold,
                mr_rsi_overbought=row.mr_rsi_overbought,
                mr_atr_sl_mult=row.mr_atr_sl_mult,
                mr_bb_proximity=row.mr_bb_proximity,
                bv_atr_sl_mult=row.bv_atr_sl_mult,
                bv_atr_tp_mult=row.bv_atr_tp_mult,
                bv_compression_mode=row.bv_compression_mode,
                bv_compression_lookback=row.bv_compression_lookback,
                cooldown_bars=row.cooldown_bars,
                # Quant Engine V1 — use `or default` to handle NULL columns
                enable_structure_engine=row.enable_structure_engine if row.enable_structure_engine is not None else False,
                htf_alignment_required=row.htf_alignment_required if row.htf_alignment_required is not None else False,
                max_trades_per_day=row.max_trades_per_day if row.max_trades_per_day is not None else 5,
                context_filter_enabled=row.context_filter_enabled if row.context_filter_enabled is not None else False,
                # Trailing Stop
                trailing_stop_enabled=row.trailing_stop_enabled if row.trailing_stop_enabled is not None else False,
                trailing_atr_trigger=row.trailing_atr_trigger if row.trailing_atr_trigger is not None else 1.0,
                trailing_atr_distance=row.trailing_atr_distance if row.trailing_atr_distance is not None else 0.5,
                breakeven_atr_trigger=row.breakeven_atr_trigger if row.breakeven_atr_trigger is not None else 1.0,
                # Trend Structure V1
                ts_atr_sl_mult=row.ts_atr_sl_mult if row.ts_atr_sl_mult is not None else 1.5,
                ts_atr_tp_mult=row.ts_atr_tp_mult if row.ts_atr_tp_mult is not None else 3.0,
                updated_at=row.updated_at,
            )
    finally:
        session.close()
    return _settings_cache


def apply_settings_to_engines(settings: StrategySettings):
    """Apply cached settings to live strategy, regime detector, and all components."""
    if _strategy_manager is None:
        return
    _strategy_manager.regime_detector.apply_settings(settings)
    for strategy in _strategy_manager.strategies.values():
        strategy.apply_settings(settings)
    if _trailing_manager is not None:
        _trailing_manager.apply_settings(settings)
    if _context_filter is not None:
        _context_filter.apply_settings(settings)
    if _trade_limiter is not None:
        _trade_limiter.apply_settings(settings)


def get_settings_cache() -> StrategySettings:
    """Return the in-memory settings cache (never hits DB)."""
    if _settings_cache is None:
        return load_settings_cache()
    return _settings_cache


# ==================================================================
# Market endpoints (existing)
# ==================================================================
@router.get("/health")
async def health():
    uptime = time.time() - _start_time
    active_tfs = [
        tf
        for tf in TIMEFRAMES
        if tf in _market_cache.candles and len(_market_cache.candles[tf]) > 0
    ]
    return {
        "status": "ok",
        "symbol": SYMBOL,
        "uptime_seconds": round(uptime, 1),
        "active_timeframes": active_tfs,
        "candle_counts": {
            tf: len(_market_cache.candles.get(tf, []))
            for tf in TIMEFRAMES
        },
    }


@router.get("/market-state")
async def get_market_state(timeframe: str = Query(default="5m")):
    if timeframe not in TIMEFRAMES:
        return {"error": f"Invalid timeframe. Use one of: {TIMEFRAMES}"}
    state = _market_states.get(timeframe)
    if state is None:
        return {"error": f"No data available yet for {timeframe}"}
    return state.model_dump()


# ==================================================================
# Wallet endpoints
# ==================================================================
@router.get("/wallet")
async def get_wallet():
    return _wallet_engine.get_state().model_dump()


@router.post("/wallet/init")
async def wallet_init(req: WalletInitRequest):
    try:
        state = _wallet_engine.init_balance(req.initial_balance)
        return state.model_dump()
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/wallet/deposit")
async def wallet_deposit(req: WalletDepositRequest):
    try:
        state = _wallet_engine.deposit(req.amount, req.note)
        return state.model_dump()
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/wallet/withdraw")
async def wallet_withdraw(req: WalletWithdrawRequest):
    try:
        state = _wallet_engine.withdraw(req.amount, req.note)
        return state.model_dump()
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/wallet/transactions")
async def wallet_transactions(
    limit: int = Query(default=200, ge=1, le=1000),
    tx_type: str | None = Query(default=None),
):
    records, total = _wallet_engine.get_transactions(limit, tx_type)
    return {
        "transactions": [r.model_dump() for r in records],
        "total_count": total,
    }


# ==================================================================
# Risk endpoints
# ==================================================================
@router.get("/risk-settings")
async def get_risk_settings():
    return _risk_engine.get_settings().model_dump()


@router.post("/risk-settings")
async def update_risk_settings(req: RiskSettingsUpdate):
    settings = _risk_engine.update_settings(req)
    return settings.model_dump()


@router.post("/risk/validate-tradeplan")
async def validate_tradeplan(plan: TradePlan):
    wallet_state = _wallet_engine.get_state()
    result = _risk_engine.validate(plan, wallet_state)
    return result.model_dump()


# ==================================================================
# Strategy Settings endpoints
# ==================================================================
@router.get("/strategy-settings")
async def get_strategy_settings():
    settings = get_settings_cache()
    return settings.model_dump()


@router.put("/strategy-settings")
async def update_strategy_settings(req: StrategySettingsUpdate):
    """Update strategy settings, refresh cache, and apply to live engines."""
    global _settings_cache
    session = _db_session_factory()
    try:
        row = session.query(StrategySettingsRow).first()
        if row is None:
            row = StrategySettingsRow()
            session.add(row)
            # Initialize all fields with defaults before applying partial update
            defaults = StrategySettings()
            for field, value in defaults.model_dump(exclude={"updated_at"}).items():
                setattr(row, field, value)
        for field, value in req.model_dump(exclude_none=True).items():
            setattr(row, field, value)
        row.updated_at = time.time()
        session.commit()
    finally:
        session.close()

    # Refresh cache and apply to live engines immediately
    settings = load_settings_cache()
    apply_settings_to_engines(settings)
    logger.info("Strategy settings updated and applied (version %s)", settings.version_hash())
    return settings.model_dump()


@router.post("/strategy-settings/reset")
async def reset_strategy_settings():
    """Reset all strategy settings to defaults."""
    global _settings_cache
    defaults = StrategySettings()
    session = _db_session_factory()
    try:
        row = session.query(StrategySettingsRow).first()
        if row is None:
            row = StrategySettingsRow()
            session.add(row)
        for field, value in defaults.model_dump(exclude={"updated_at"}).items():
            setattr(row, field, value)
        row.updated_at = time.time()
        session.commit()
    finally:
        session.close()

    settings = load_settings_cache()
    apply_settings_to_engines(settings)
    logger.info("Strategy settings reset to defaults")
    return settings.model_dump()


# ==================================================================
# Execution / Live Trade endpoints
# ==================================================================
@router.get("/live-position")
async def get_live_position():
    """Return active position with live PnL, or null."""
    if _execution_engine is None or not _execution_engine.has_position():
        return {"position": None}

    pos = _execution_engine.position
    live_price = _binance_stream.ticker.price if _binance_stream else pos.entry_price

    if pos.direction.value == "LONG":
        pnl = (live_price - pos.entry_price) * pos.size_units
    else:
        pnl = (pos.entry_price - live_price) * pos.size_units

    return {
        "position": {
            **pos.model_dump(),
            "live_price": live_price,
            "live_pnl_usd": round(pnl, 4),
            "live_pnl_pct": round(pnl / pos.notional_usd * 100, 2) if pos.notional_usd else 0,
        }
    }


@router.get("/trades/recent")
async def get_recent_trades(limit: int = Query(default=50, ge=1, le=500)):
    trades = _execution_engine.get_recent_trades(limit)
    return {"trades": [t.model_dump() for t in trades]}


@router.post("/position/close")
async def manual_close_position():
    """Manually close active position at current market price."""
    if _execution_engine is None or not _execution_engine.has_position():
        raise HTTPException(status_code=404, detail="No active position")

    price = _binance_stream.ticker.price if _binance_stream else 0
    if price <= 0:
        raise HTTPException(status_code=503, detail="No ticker price available")

    ts = _binance_stream.ticker.timestamp
    trade = _execution_engine.close_position("MANUAL", price, ts)
    return trade.model_dump()


# ==================================================================
# Regime + Strategy endpoints
# ==================================================================
@router.get("/regime-state")
async def get_regime_state():
    """Return current detected market regime."""
    if _strategy_manager is None or _strategy_manager.current_regime is None:
        return {"regime": None}
    return _strategy_manager.current_regime.model_dump()


@router.get("/shadow/positions")
async def get_shadow_positions():
    """Return active shadow positions for all strategies."""
    result = {}
    for sid, engine in _shadow_engines.items():
        if engine.has_position():
            pos = engine.position
            live_price = _binance_stream.ticker.price if _binance_stream else pos.entry_price
            if pos.direction.value == "LONG":
                pnl = (live_price - pos.entry_price) * pos.size_units
            else:
                pnl = (pos.entry_price - live_price) * pos.size_units
            result[sid] = {
                **pos.model_dump(),
                "live_price": live_price,
                "live_pnl_usd": round(pnl, 4),
            }
        else:
            result[sid] = None
    return {"positions": result}


@router.get("/shadow/trades")
async def get_shadow_trades(
    limit: int = Query(default=50, ge=1, le=500),
    strategy_id: str = Query(default=None),
):
    """Return recent closed shadow trades, optionally filtered by strategy."""
    all_trades = []
    engines = _shadow_engines.items()
    if strategy_id:
        engines = [(sid, e) for sid, e in engines if sid == strategy_id]
    for sid, engine in engines:
        trades = engine.get_recent_trades(limit)
        all_trades.extend([t.model_dump() for t in trades])
    # Sort by close_ts descending
    all_trades.sort(key=lambda t: t.get("close_ts") or 0, reverse=True)
    return {"trades": all_trades[:limit]}


@router.get("/strategy-stats")
async def get_strategy_stats():
    """Compute and return stats per strategy from real + shadow trades."""
    from backend.db.database import get_session

    session = get_session()
    stats = {}

    try:
        # Collect all strategy IDs
        strategy_ids = set()
        if _strategy_manager:
            strategy_ids = set(_strategy_manager.strategies.keys())

        for sid in strategy_ids:
            # Real trades
            real_rows = (
                session.query(TradeRecordRow)
                .filter(
                    TradeRecordRow.close_ts.isnot(None),
                    TradeRecordRow.strategy_id == sid,
                )
                .all()
            )
            # Shadow trades
            shadow_rows = (
                session.query(ShadowTradeRecordRow)
                .filter(
                    ShadowTradeRecordRow.close_ts.isnot(None),
                    ShadowTradeRecordRow.strategy_id == sid,
                )
                .all()
            )

            all_trades = real_rows + shadow_rows
            trades_count = len(all_trades)

            def _compute_sub_stats(rows):
                if not rows:
                    return {"count": 0, "wins": 0, "losses": 0, "win_rate": 0.0,
                            "total_pnl": 0.0, "avg_pnl": 0.0, "best": 0.0, "worst": 0.0}
                p = [(r.pnl_usd or 0) - (r.fees_usd or 0) for r in rows]
                w = sum(1 for x in p if x > 0)
                return {
                    "count": len(rows), "wins": w, "losses": len(rows) - w,
                    "win_rate": round(w / len(rows) * 100, 1),
                    "total_pnl": round(sum(p), 2), "avg_pnl": round(sum(p) / len(rows), 2),
                    "best": round(max(p), 2), "worst": round(min(p), 2),
                }

            if trades_count == 0:
                empty = _compute_sub_stats([])
                stats[sid] = {
                    "trades_count": 0, "wins": 0, "losses": 0,
                    "win_rate": 0.0, "total_pnl": 0.0, "avg_pnl": 0.0,
                    "best_trade": 0.0, "worst_trade": 0.0,
                    "real_trades": 0, "shadow_trades": 0,
                    "real": empty, "shadow": empty,
                }
                continue

            pnls = [(r.pnl_usd or 0) - (r.fees_usd or 0) for r in all_trades]
            wins = sum(1 for p in pnls if p > 0)
            losses = sum(1 for p in pnls if p <= 0)

            stats[sid] = {
                "trades_count": trades_count,
                "wins": wins,
                "losses": losses,
                "win_rate": round(wins / trades_count * 100, 1) if trades_count > 0 else 0,
                "total_pnl": round(sum(pnls), 2),
                "avg_pnl": round(sum(pnls) / trades_count, 2),
                "best_trade": round(max(pnls), 2),
                "worst_trade": round(min(pnls), 2),
                "real_trades": len(real_rows),
                "shadow_trades": len(shadow_rows),
                "real": _compute_sub_stats(real_rows),
                "shadow": _compute_sub_stats(shadow_rows),
            }
    finally:
        session.close()

    # Add active/shadow status
    active_id = None
    if _strategy_manager and _strategy_manager.current_regime:
        active_id = _strategy_manager.regime_map.get(
            _strategy_manager.current_regime.regime
        )

    for sid in stats:
        stats[sid]["is_active"] = (sid == active_id)

    return {"stats": stats, "active_strategy": active_id}


# ==================================================================
# WebSocket — streams ticker + market state updates
# ==================================================================
_ws_clients: set[WebSocket] = set()
_state_update_event = asyncio.Event()
_last_updated_tf: str = ""


def notify_state_update(timeframe: str):
    """Called when a new MarketState is computed."""
    global _last_updated_tf
    _last_updated_tf = timeframe
    _state_update_event.set()


@router.websocket("/ws/market-data")
async def ws_market_data(websocket: WebSocket):
    await websocket.accept()
    _ws_clients.add(websocket)
    logger.info("WebSocket client connected (%d total)", len(_ws_clients))

    try:
        # Send initial state for all timeframes
        for tf, state in _market_states.items():
            if state is not None:
                await websocket.send_json(
                    {
                        "type": "market_state",
                        "timeframe": tf,
                        "data": state.model_dump(),
                    }
                )

        # Stream ticker and state updates
        while True:
            await asyncio.sleep(TICKER_BROADCAST_INTERVAL)
            if _binance_stream and _binance_stream.ticker.price > 0:
                await websocket.send_json(
                    {
                        "type": "ticker",
                        "data": _binance_stream.ticker.model_dump(),
                    }
                )
    except WebSocketDisconnect:
        pass
    except Exception:
        logger.exception("WebSocket error")
    finally:
        _ws_clients.discard(websocket)
        logger.info("WebSocket client disconnected (%d remain)", len(_ws_clients))


async def broadcast_state_update(timeframe: str, state):
    """Broadcast a market state update to all connected clients."""
    data = {
        "type": "market_state",
        "timeframe": timeframe,
        "data": state.model_dump(),
    }
    dead = set()
    for ws in _ws_clients:
        try:
            await ws.send_json(data)
        except Exception:
            dead.add(ws)
    _ws_clients.difference_update(dead)
