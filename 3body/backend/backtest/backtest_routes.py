"""FastAPI routes for the backtest engine."""

import json
import logging
from typing import Optional

from fastapi import APIRouter, HTTPException, BackgroundTasks
from pydantic import BaseModel, Field

from backend.config import (
    DEFAULT_INITIAL_BALANCE,
    DEFAULT_CAPITAL_PER_TRADE,
    DEFAULT_FEE_RATE,
    DEFAULT_SLIPPAGE,
    DEFAULT_MIN_RR,
    DEFAULT_LEVERAGE,
)
from backend.db.models import (
    BacktestRunRow,
    BacktestTradeRow,
    BacktestShadowTradeRow,
)
from backend.backtest.backtest_engine import BacktestEngine
from backend.backtest.report_models import (
    BacktestConfig,
    BacktestMetrics,
    BacktestReport,
    BacktestTrade,
    EquityPoint,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/backtest", tags=["backtest"])

# Set by init_backtest_routes() from main.py
_get_session = None


def init_backtest_routes(session_factory):
    """Store the DB session factory for route handlers."""
    global _get_session
    _get_session = session_factory


def _session():
    if _get_session is None:
        raise RuntimeError("Backtest routes not initialized")
    return _get_session()


class BacktestRequest(BaseModel):
    csv_path: str
    start_ts: Optional[int] = None
    end_ts: Optional[int] = None
    initial_balance: float = Field(default=DEFAULT_INITIAL_BALANCE, gt=0)
    capital_per_trade: float = Field(default=DEFAULT_CAPITAL_PER_TRADE, gt=0)
    fee_rate_pct: float = Field(default=DEFAULT_FEE_RATE, ge=0)
    slippage_pct: float = Field(default=0.0, ge=0)
    min_rr: float = Field(default=DEFAULT_MIN_RR, gt=0)
    leverage: float = Field(default=DEFAULT_LEVERAGE, gt=0)
    mode: str = Field(default="single")


def _run_backtest_task(config: BacktestConfig, run_id: str):
    """Runs backtest synchronously (called from BackgroundTasks)."""
    try:
        session = _session()
        engine = BacktestEngine(config, persist_session=session)
        engine.run(run_id=run_id)
        session.close()
    except Exception:
        logger.exception("Backtest %s failed", run_id)


@router.post("/run")
async def run_backtest(request: BacktestRequest, background_tasks: BackgroundTasks):
    """Launch a backtest. Returns immediately with a run ID."""
    from uuid import uuid4
    from backend.api.routes import get_settings_cache

    # Read current strategy settings from in-memory cache (no DB hit)
    strategy_settings = get_settings_cache()

    config = BacktestEngine.build_config(
        csv_path=request.csv_path,
        start_ts=request.start_ts,
        end_ts=request.end_ts,
        initial_balance=request.initial_balance,
        capital_per_trade=request.capital_per_trade,
        fee_rate_pct=request.fee_rate_pct,
        slippage_pct=request.slippage_pct,
        min_rr=request.min_rr,
        leverage=request.leverage,
        mode=request.mode,
        strategy_settings=strategy_settings,
    )

    run_id = str(uuid4())
    background_tasks.add_task(_run_backtest_task, config, run_id)
    return {"id": run_id, "status": "running"}


@router.get("/list")
async def list_backtests():
    """List all backtest runs with summary."""
    session = _session()
    rows = (
        session.query(BacktestRunRow)
        .order_by(BacktestRunRow.created_at.desc())
        .limit(100)
        .all()
    )
    result = []
    for r in rows:
        summary = {"total_trades": 0, "win_rate": 0, "total_pnl": 0, "max_drawdown_pct": 0}
        if r.metrics_json:
            try:
                m = json.loads(r.metrics_json)
                summary = {
                    "total_trades": m.get("total_trades", 0),
                    "win_rate": m.get("win_rate", 0),
                    "total_pnl": m.get("total_pnl", 0),
                    "max_drawdown_pct": m.get("max_drawdown_pct", 0),
                }
            except json.JSONDecodeError:
                pass
        result.append({
            "id": r.id,
            "created_at": r.created_at,
            "status": r.status,
            "symbol": r.symbol,
            "timeframe": r.timeframe,
            "start_ts": r.start_ts,
            "end_ts": r.end_ts,
            "metrics_summary": summary,
        })
    session.close()
    return result


@router.get("/last-config")
async def get_last_config():
    """Return the config of the most recent completed/failed backtest run."""
    session = _session()
    row = (
        session.query(BacktestRunRow)
        .filter(BacktestRunRow.status.in_(["completed", "failed"]))
        .order_by(BacktestRunRow.created_at.desc())
        .first()
    )
    if row is None:
        session.close()
        return {"config": None}
    config = json.loads(row.config_json) if row.config_json else None
    session.close()
    return {"config": config, "run_id": row.id, "status": row.status}


@router.get("/{run_id}")
async def get_report(run_id: str):
    """Get the full backtest report."""
    session = _session()
    row = session.query(BacktestRunRow).get(run_id)
    if row is None:
        session.close()
        raise HTTPException(status_code=404, detail="Backtest not found")

    result = {
        "id": row.id,
        "status": row.status,
        "created_at": row.created_at,
        "config": json.loads(row.config_json) if row.config_json else None,
        "metrics": json.loads(row.metrics_json) if row.metrics_json else None,
        "equity_curve": json.loads(row.equity_json) if row.equity_json else [],
        "regime_history": json.loads(row.regime_json) if row.regime_json else [],
        "instrumentation": json.loads(row.instrumentation_json) if row.instrumentation_json else None,
        "error": row.error,
    }

    # Strategy breakdown from trades
    if row.status == "completed":
        trades = (
            session.query(BacktestTradeRow)
            .filter_by(run_id=run_id)
            .all()
        )
        shadow_trades = (
            session.query(BacktestShadowTradeRow)
            .filter_by(run_id=run_id)
            .all()
        )

        from backend.backtest.metrics import compute_strategy_breakdown
        from backend.backtest.report_models import BacktestTrade as BT

        bt_trades = [_row_to_bt(t) for t in trades]
        bt_shadow = [_row_to_bt(t) for t in shadow_trades]
        breakdown = compute_strategy_breakdown(bt_trades, bt_shadow, set())
        result["strategy_breakdown"] = [b.model_dump() for b in breakdown]
    else:
        result["strategy_breakdown"] = []

    session.close()
    return result


@router.get("/{run_id}/trades")
async def get_trades(run_id: str):
    """Get active trades from a backtest."""
    session = _session()
    _check_run_exists(session, run_id)
    rows = (
        session.query(BacktestTradeRow)
        .filter_by(run_id=run_id)
        .order_by(BacktestTradeRow.entry_ts)
        .all()
    )
    result = [_trade_row_to_dict(r) for r in rows]
    session.close()
    return {"trades": result}


@router.get("/{run_id}/shadow-trades")
async def get_shadow_trades(run_id: str):
    """Get shadow trades from a backtest."""
    session = _session()
    _check_run_exists(session, run_id)
    rows = (
        session.query(BacktestShadowTradeRow)
        .filter_by(run_id=run_id)
        .order_by(BacktestShadowTradeRow.entry_ts)
        .all()
    )
    result = [_trade_row_to_dict(r) for r in rows]
    session.close()
    return {"trades": result}


@router.get("/{run_id}/compare/{other_id}")
async def compare_backtests(run_id: str, other_id: str):
    """Compare metrics between two backtest runs."""
    session = _session()
    row_a = session.query(BacktestRunRow).get(run_id)
    row_b = session.query(BacktestRunRow).get(other_id)
    session.close()

    if row_a is None or row_b is None:
        raise HTTPException(status_code=404, detail="One or both backtests not found")

    if row_a.status != "completed" or row_b.status != "completed":
        raise HTTPException(status_code=400, detail="Both backtests must be completed")

    metrics_a = json.loads(row_a.metrics_json) if row_a.metrics_json else {}
    metrics_b = json.loads(row_b.metrics_json) if row_b.metrics_json else {}

    def _delta(key):
        return round((metrics_a.get(key, 0) or 0) - (metrics_b.get(key, 0) or 0), 4)

    return {
        "run_a": {"id": run_id, "metrics": metrics_a},
        "run_b": {"id": other_id, "metrics": metrics_b},
        "diff": {
            "win_rate_delta": _delta("win_rate"),
            "total_pnl_delta": _delta("total_pnl"),
            "sharpe_delta": _delta("sharpe_ratio"),
            "max_dd_delta": _delta("max_drawdown_pct"),
            "return_pct_delta": _delta("return_pct"),
            "profit_factor_delta": _delta("profit_factor"),
        },
    }


# ------------------------------------------------------------------
# Helpers
# ------------------------------------------------------------------

def _check_run_exists(session, run_id: str):
    row = session.query(BacktestRunRow).get(run_id)
    if row is None:
        session.close()
        raise HTTPException(status_code=404, detail="Backtest not found")


def _trade_row_to_dict(row) -> dict:
    return {
        "trade_id": row.trade_id,
        "strategy_id": row.strategy_id,
        "regime": row.regime,
        "direction": row.direction,
        "entry_ts": row.entry_ts,
        "exit_ts": row.exit_ts,
        "entry_price": row.entry_price,
        "exit_price": row.exit_price,
        "size_units": row.size_units,
        "notional_usd": row.notional_usd,
        "pnl_usd": row.pnl_usd,
        "fees_usd": row.fees_usd,
        "close_reason": row.close_reason,
    }


def _row_to_bt(row) -> BacktestTrade:
    return BacktestTrade(
        trade_id=row.trade_id,
        strategy_id=row.strategy_id,
        regime=row.regime,
        direction=row.direction,
        entry_ts=row.entry_ts,
        exit_ts=row.exit_ts,
        entry_price=row.entry_price,
        exit_price=row.exit_price,
        size_units=row.size_units,
        notional_usd=row.notional_usd,
        pnl_usd=row.pnl_usd,
        fees_usd=row.fees_usd,
        stop_price=getattr(row, "stop_price", None),
        close_reason=row.close_reason,
    )
