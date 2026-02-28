"""Compute backtest performance metrics from trade records and equity curve."""

import math
from typing import Optional

from backend.backtest.report_models import (
    BacktestMetrics,
    StrategyBreakdown,
    EquityPoint,
    BacktestTrade,
)


def compute_equity_curve(
    snapshots: list[tuple[int, float]],
) -> list[EquityPoint]:
    """Convert (timestamp_ms, balance) snapshots to equity curve with drawdown."""
    peak = 0.0
    points: list[EquityPoint] = []
    for ts, bal in snapshots:
        peak = max(peak, bal)
        dd_pct = (peak - bal) / peak * 100 if peak > 0 else 0.0
        points.append(EquityPoint(
            timestamp=ts,
            equity=round(bal, 4),
            drawdown_pct=round(dd_pct, 4),
        ))
    return points


def compute_metrics(
    trades: list[BacktestTrade],
    equity_curve: list[EquityPoint],
    start_balance: float,
    end_balance: float,
    first_price: float,
    last_price: float,
    total_bars: int,
    duration_hours: float,
) -> BacktestMetrics:
    """Compute all backtest metrics from completed trades."""
    total = len(trades)
    if total == 0:
        return BacktestMetrics(
            total_trades=0, winning_trades=0, losing_trades=0,
            win_rate=0.0, profit_factor=0.0, expectancy=0.0,
            sharpe_ratio=None,
            max_drawdown_pct=0.0, max_drawdown_usd=0.0,
            total_pnl=0.0, total_fees=0.0,
            start_balance=start_balance, end_balance=end_balance,
            return_pct=0.0,
            buy_and_hold_return_pct=_buy_and_hold_return(first_price, last_price),
            buy_and_hold_pnl=_buy_and_hold_pnl(first_price, last_price, start_balance),
            total_bars=total_bars, duration_hours=duration_hours,
        )

    pnls = [(t.pnl_usd or 0.0) - (t.fees_usd or 0.0) for t in trades]
    gross_pnls = [t.pnl_usd or 0.0 for t in trades]
    fees = [t.fees_usd or 0.0 for t in trades]

    wins = [p for p in pnls if p > 0]
    losses = [p for p in pnls if p <= 0]

    win_rate = len(wins) / total * 100 if total > 0 else 0.0
    gross_profit = sum(wins) if wins else 0.0
    gross_loss = abs(sum(losses)) if losses else 0.0
    profit_factor = gross_profit / gross_loss if gross_loss > 0 else 999.99
    expectancy = sum(pnls) / total

    # Max drawdown from equity curve
    max_dd_pct = max((p.drawdown_pct for p in equity_curve), default=0.0)
    peak_equity = 0.0
    max_dd_usd = 0.0
    for p in equity_curve:
        peak_equity = max(peak_equity, p.equity)
        dd_usd = peak_equity - p.equity
        max_dd_usd = max(max_dd_usd, dd_usd)

    total_pnl = sum(pnls)  # net PnL (after fees)
    total_fees_sum = sum(fees)

    return_pct = (end_balance - start_balance) / start_balance * 100 if start_balance > 0 else 0.0

    sharpe = _compute_sharpe(pnls)

    # Advanced metrics
    avg_winner = round(sum(wins) / len(wins), 4) if wins else None
    avg_loser = round(sum(losses) / len(losses), 4) if losses else None
    max_consec_losses = _max_consecutive_losses(pnls)

    avg_bars = None
    bar_durations = []
    for t in trades:
        if t.entry_ts is not None and t.exit_ts is not None and t.exit_ts > t.entry_ts:
            bars = (t.exit_ts - t.entry_ts) / 300.0  # 300s per 5m bar (ts is in seconds)
            bar_durations.append(bars)
    if bar_durations:
        avg_bars = round(sum(bar_durations) / len(bar_durations), 2)

    # Quant Engine V1 metrics
    sortino = _compute_sortino(pnls)
    calmar = _compute_calmar(return_pct, max_dd_pct, duration_hours)
    trades_per_day = round(total / (duration_hours / 24), 2) if duration_hours > 0 else None
    r_multiples = _compute_r_multiples(trades)
    expectancy_per_regime = _compute_expectancy_per_regime(trades)

    return BacktestMetrics(
        total_trades=total,
        winning_trades=len(wins),
        losing_trades=len(losses),
        win_rate=round(win_rate, 2),
        profit_factor=round(profit_factor, 4),
        expectancy=round(expectancy, 4),
        sharpe_ratio=round(sharpe, 4) if sharpe is not None else None,
        max_drawdown_pct=round(max_dd_pct, 4),
        max_drawdown_usd=round(max_dd_usd, 4),
        total_pnl=round(total_pnl, 4),
        total_fees=round(total_fees_sum, 4),
        start_balance=start_balance,
        end_balance=round(end_balance, 4),
        return_pct=round(return_pct, 4),
        buy_and_hold_return_pct=_buy_and_hold_return(first_price, last_price),
        buy_and_hold_pnl=_buy_and_hold_pnl(first_price, last_price, start_balance),
        total_bars=total_bars,
        duration_hours=round(duration_hours, 2),
        avg_winner=avg_winner,
        avg_loser=avg_loser,
        max_consecutive_losses=max_consec_losses,
        avg_bars_in_trade=avg_bars,
        sortino_ratio=round(sortino, 4) if sortino is not None else None,
        calmar_ratio=round(calmar, 4) if calmar is not None else None,
        trades_per_day_avg=trades_per_day,
        expectancy_per_regime=expectancy_per_regime,
        r_multiple_distribution=r_multiples,
    )


def compute_strategy_breakdown(
    trades: list[BacktestTrade],
    shadow_trades: list[BacktestTrade],
    active_strategy_ids: set[str],
) -> list[StrategyBreakdown]:
    """Group trades by strategy_id and compute per-strategy stats."""
    by_strategy: dict[str, list[BacktestTrade]] = {}

    for t in trades:
        by_strategy.setdefault(t.strategy_id, []).append(t)
    for t in shadow_trades:
        by_strategy.setdefault(t.strategy_id, []).append(t)

    result: list[StrategyBreakdown] = []
    for sid, strades in by_strategy.items():
        pnls = [(t.pnl_usd or 0.0) - (t.fees_usd or 0.0) for t in strades]
        wins = [p for p in pnls if p > 0]
        losses = [p for p in pnls if p <= 0]
        total = len(pnls)

        result.append(StrategyBreakdown(
            strategy_id=sid,
            is_active=sid in active_strategy_ids,
            total_trades=total,
            winning_trades=len(wins),
            losing_trades=len(losses),
            win_rate=round(len(wins) / total * 100, 2) if total > 0 else 0.0,
            total_pnl=round(sum(pnls), 4),
            avg_pnl=round(sum(pnls) / total, 4) if total > 0 else 0.0,
            best_trade=round(max(pnls), 4) if pnls else 0.0,
            worst_trade=round(min(pnls), 4) if pnls else 0.0,
        ))

    return result


def _compute_sharpe(
    net_pnls: list[float], risk_free: float = 0.0,
) -> Optional[float]:
    """Annualized Sharpe from per-trade net PnLs.

    Uses trade count scaling: sqrt(trades_per_year) ≈ sqrt(105120) for 5m bars.
    Returns None if std is zero or fewer than 2 trades.
    """
    if len(net_pnls) < 2:
        return None
    mean = sum(net_pnls) / len(net_pnls) - risk_free
    variance = sum((p - mean) ** 2 for p in net_pnls) / (len(net_pnls) - 1)
    std = math.sqrt(variance) if variance > 0 else 0.0
    if std == 0:
        return None
    # Annualize: assume ~105120 five-minute bars per year
    return (mean / std) * math.sqrt(105120)


def _max_consecutive_losses(pnls: list[float]) -> int:
    """Count the longest streak of consecutive losses."""
    max_streak = 0
    current = 0
    for p in pnls:
        if p <= 0:
            current += 1
            max_streak = max(max_streak, current)
        else:
            current = 0
    return max_streak


def _compute_sortino(
    net_pnls: list[float], risk_free: float = 0.0,
) -> Optional[float]:
    """Sortino ratio — like Sharpe but only penalizes downside deviation."""
    if len(net_pnls) < 2:
        return None
    mean = sum(net_pnls) / len(net_pnls) - risk_free
    downside = [min(p, 0.0) for p in net_pnls]
    down_var = sum(d ** 2 for d in downside) / (len(net_pnls) - 1)
    down_std = math.sqrt(down_var) if down_var > 0 else 0.0
    if down_std == 0:
        return None
    return (mean / down_std) * math.sqrt(105120)


def _compute_calmar(
    return_pct: float, max_dd_pct: float, duration_hours: float,
) -> Optional[float]:
    """Calmar ratio — annualized return / max drawdown."""
    if max_dd_pct == 0 or duration_hours <= 0:
        return None
    years = duration_hours / 8760.0
    if years == 0:
        return None
    annualized_return = return_pct / years
    return annualized_return / max_dd_pct


def _compute_r_multiples(trades: list[BacktestTrade]) -> list[float]:
    """Compute R-multiple for each trade (PnL / initial risk).

    Requires stop_price on the trade model.  If unavailable, returns empty list.
    """
    r_multiples: list[float] = []
    for t in trades:
        stop_price = getattr(t, "stop_price", None)
        if t.entry_price and stop_price and t.pnl_usd is not None and t.size_units:
            risk_per_unit = abs(t.entry_price - stop_price)
            if risk_per_unit > 0:
                initial_risk = risk_per_unit * t.size_units
                r = (t.pnl_usd - (t.fees_usd or 0.0)) / initial_risk
                r_multiples.append(round(r, 2))
    return r_multiples


def _compute_expectancy_per_regime(
    trades: list[BacktestTrade],
) -> dict[str, float]:
    """Compute average net PnL per trade, grouped by regime."""
    by_regime: dict[str, list[float]] = {}
    for t in trades:
        regime = t.regime or "UNKNOWN"
        pnl = (t.pnl_usd or 0.0) - (t.fees_usd or 0.0)
        by_regime.setdefault(regime, []).append(pnl)
    return {
        r: round(sum(pnls) / len(pnls), 4) if pnls else 0.0
        for r, pnls in by_regime.items()
    }


def _buy_and_hold_return(first_price: float, last_price: float) -> float:
    if first_price <= 0:
        return 0.0
    return round((last_price - first_price) / first_price * 100, 4)


def _buy_and_hold_pnl(
    first_price: float, last_price: float, capital: float,
) -> float:
    if first_price <= 0:
        return 0.0
    return round((last_price - first_price) / first_price * capital, 4)
