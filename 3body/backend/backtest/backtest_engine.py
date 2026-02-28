"""BacktestEngine — deterministic replay of the trading pipeline on historical data."""

import json
import logging
import time as _time
from uuid import uuid4

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session

from backend.db.models import (
    Base,
    RiskSettingsRow,
    BacktestRunRow,
    BacktestTradeRow,
    BacktestShadowTradeRow,
)
from backend.config import (
    SYMBOL,
    DEFAULT_INITIAL_BALANCE,
    DEFAULT_CAPITAL_PER_TRADE,
    DEFAULT_FEE_RATE,
    DEFAULT_SLIPPAGE,
    DEFAULT_MIN_RR,
    DEFAULT_LEVERAGE,
    MIN_BARS_BETWEEN_TRADES,
)
from backend.wallet.wallet_engine import WalletEngine
from backend.risk.risk_engine import RiskEngine
from backend.execution.execution_engine import ExecutionEngine
from backend.execution.shadow_engine import ShadowExecutionEngine
from backend.regime.regime_detector import RegimeDetector
from backend.regime.regime_models import MarketRegime
from backend.strategies.trend_following import TrendFollowingStrategy
from backend.strategies.mean_reversion import MeanReversionStrategy
from backend.strategies.breakout_volatility import BreakoutVolatilityStrategy
from backend.strategies.trend_structure import TrendStructureStrategy
from backend.strategies.manager import StrategyManager
from backend.filters.context_filter import ContextFilter
from backend.filters.trade_limiter import TradeLimiter
from backend.execution.trailing_stop import TrailingStopManager

from backend.backtest.data_loader import DataLoader
from backend.backtest.market_state_builder import MarketStateBuilder, MultiTimeframeBuilder
from backend.backtest.execution_backtest import (
    IntrabarSimulator,
    apply_entry_slippage,
    apply_exit_slippage,
)
from backend.backtest.metrics import (
    compute_metrics,
    compute_strategy_breakdown,
    compute_equity_curve,
)
from backend.backtest.report_models import (
    BacktestReport,
    BacktestConfig,
    BacktestTrade,
    InstrumentationStats,
)

logger = logging.getLogger(__name__)

SHADOW_BALANCE = 1_000_000.0


class BacktestEngine:
    """Runs a deterministic backtest over historical OHLCV data.

    Creates in-memory SQLite databases for execution, freezes all config
    at start, persists results to the main DB on completion.
    """

    def __init__(self, config: BacktestConfig, persist_session: Session | None = None):
        """
        Args:
            config: Frozen backtest configuration.
            persist_session: Main DB session for persisting results.
                             If None, results are not persisted (test mode).
        """
        self.config = config
        self.persist_session = persist_session

    @staticmethod
    def build_config(
        csv_path: str,
        start_ts: int | None = None,
        end_ts: int | None = None,
        initial_balance: float = DEFAULT_INITIAL_BALANCE,
        capital_per_trade: float = DEFAULT_CAPITAL_PER_TRADE,
        fee_rate_pct: float = DEFAULT_FEE_RATE,
        slippage_pct: float = DEFAULT_SLIPPAGE,
        min_rr: float = DEFAULT_MIN_RR,
        leverage: float = DEFAULT_LEVERAGE,
        strategy_settings=None,
        **overrides,
    ) -> BacktestConfig:
        """Build a BacktestConfig by reading instance defaults and applying overrides.

        Args:
            strategy_settings: Optional StrategySettings to use as base values.
                               If None, uses instance defaults from constructors.
        """
        detector = RegimeDetector()
        tf = TrendFollowingStrategy()
        mr = MeanReversionStrategy()
        bv = BreakoutVolatilityStrategy()

        # Apply persisted settings if provided
        if strategy_settings is not None:
            detector.apply_settings(strategy_settings)
            tf.apply_settings(strategy_settings)
            mr.apply_settings(strategy_settings)
            bv.apply_settings(strategy_settings)

        defaults = dict(
            csv_path=csv_path,
            start_ts=start_ts,
            end_ts=end_ts,
            initial_balance=initial_balance,
            symbol=SYMBOL,
            timeframe="5m",
            capital_per_trade=capital_per_trade,
            fee_rate_pct=fee_rate_pct,
            slippage_pct=slippage_pct,
            min_rr=min_rr,
            leverage=leverage,
            cooldown_bars=strategy_settings.cooldown_bars if strategy_settings else MIN_BARS_BETWEEN_TRADES,
            # Regime thresholds (from instance attrs)
            regime_adx_trend_threshold=detector.adx_trend_threshold,
            regime_adx_weak_threshold=detector.adx_weak_threshold,
            regime_atr_high_percentile=detector.atr_high_percentile,
            regime_atr_low_percentile=detector.atr_low_percentile,
            regime_bb_wide_threshold=detector.bb_wide_threshold,
            # TrendFollowing
            tf_adx_min=tf.adx_min,
            tf_atr_sl_mult=tf.atr_sl_mult,
            tf_atr_tp_mult=tf.atr_tp_mult,
            tf_pullback_tolerance=tf.pullback_tolerance,
            # MeanReversion
            mr_rsi_oversold=mr.rsi_oversold,
            mr_rsi_overbought=mr.rsi_overbought,
            mr_atr_sl_mult=mr.atr_sl_mult,
            mr_bb_proximity=mr.bb_proximity,
            # BreakoutVolatility
            bv_atr_sl_mult=bv.atr_sl_mult,
            bv_atr_tp_mult=bv.atr_tp_mult,
            bv_compression_mode=bv.compression_mode,
            bv_compression_lookback=bv.compression_lookback,
            # Regime map
            regime_map={r.value: sid for r, sid in StrategyManager.DEFAULT_REGIME_MAP.items()},
            # Quant Engine V1
            enable_structure_engine=getattr(strategy_settings, "enable_structure_engine", False) if strategy_settings else False,
            htf_alignment_required=getattr(strategy_settings, "htf_alignment_required", False) if strategy_settings else False,
            max_trades_per_day=getattr(strategy_settings, "max_trades_per_day", 5) if strategy_settings else 5,
            context_filter_enabled=getattr(strategy_settings, "context_filter_enabled", False) if strategy_settings else False,
            # Trailing Stop
            trailing_stop_enabled=getattr(strategy_settings, "trailing_stop_enabled", False) if strategy_settings else False,
            trailing_atr_trigger=getattr(strategy_settings, "trailing_atr_trigger", 1.0) if strategy_settings else 1.0,
            trailing_atr_distance=getattr(strategy_settings, "trailing_atr_distance", 0.5) if strategy_settings else 0.5,
            breakeven_atr_trigger=getattr(strategy_settings, "breakeven_atr_trigger", 1.0) if strategy_settings else 1.0,
            # Trend Structure V1
            ts_atr_sl_mult=getattr(strategy_settings, "ts_atr_sl_mult", 1.5) if strategy_settings else 1.5,
            ts_atr_tp_mult=getattr(strategy_settings, "ts_atr_tp_mult", 3.0) if strategy_settings else 3.0,
            # Settings version
            settings_version=strategy_settings.version_hash() if strategy_settings else None,
        )
        defaults.update(overrides)
        return BacktestConfig(**defaults)

    def run(self, run_id: str | None = None) -> BacktestReport:
        """Execute the backtest and return a BacktestReport."""
        if run_id is None:
            run_id = str(uuid4())
        config = self.config

        if config.mode != "single":
            raise NotImplementedError("Walk-forward mode planned for v0.6.0")

        # Persist running status
        self._persist_running(run_id)

        try:
            report = self._run_single(run_id)
            self._persist_completed(run_id, report)
            return report
        except Exception as e:
            logger.exception("Backtest %s failed", run_id)
            self._persist_failed(run_id, str(e))
            raise

    def _run_single(self, run_id: str) -> BacktestReport:
        """Single-pass backtest implementation."""
        config = self.config

        # 1. Load data
        loader = DataLoader()
        df_1m = loader.load_csv(config.csv_path)
        df_5m = loader.resample_5m(df_1m)

        # Resample to 15m and 1h for multi-timeframe analysis
        df_15m = loader.resample_generic(df_1m, 15)
        df_1h = loader.resample_generic(df_1m, 60)

        # 2. Create in-memory DB for active execution
        active_session = self._create_execution_session()
        wallet = WalletEngine(active_session)
        wallet.init_balance(config.initial_balance)
        risk = RiskEngine(active_session)
        execution = ExecutionEngine(wallet, active_session)

        # 3. Create strategies with frozen config (via apply_settings pattern)
        tf_strat = TrendFollowingStrategy()
        tf_strat.adx_min = config.tf_adx_min
        tf_strat.atr_sl_mult = config.tf_atr_sl_mult
        tf_strat.atr_tp_mult = config.tf_atr_tp_mult
        tf_strat.pullback_tolerance = config.tf_pullback_tolerance

        mr_strat = MeanReversionStrategy()
        mr_strat.rsi_oversold = config.mr_rsi_oversold
        mr_strat.rsi_overbought = config.mr_rsi_overbought
        mr_strat.atr_sl_mult = config.mr_atr_sl_mult
        mr_strat.bb_proximity = config.mr_bb_proximity

        bv_strat = BreakoutVolatilityStrategy()
        bv_strat.atr_sl_mult = config.bv_atr_sl_mult
        bv_strat.atr_tp_mult = config.bv_atr_tp_mult
        bv_strat.compression_mode = config.bv_compression_mode
        bv_strat.compression_lookback = config.bv_compression_lookback
        from collections import deque
        bv_strat._compression_buffer = deque(maxlen=max(1, config.bv_compression_lookback))

        strategies = [tf_strat, mr_strat, bv_strat]

        # Trend Structure strategy (only when structure engine enabled)
        if config.enable_structure_engine:
            ts_strat = TrendStructureStrategy()
            ts_strat.atr_sl_mult = config.ts_atr_sl_mult
            ts_strat.atr_tp_mult = config.ts_atr_tp_mult
            strategies.append(ts_strat)

        # Context filter & trade limiter
        context_filter = ContextFilter()
        context_filter.enabled = config.context_filter_enabled
        trade_limiter = TradeLimiter()
        trade_limiter.max_trades_per_day = config.max_trades_per_day
        trade_limiter.base_cooldown = config.cooldown_bars

        detector = RegimeDetector()
        detector.adx_trend_threshold = config.regime_adx_trend_threshold
        detector.adx_weak_threshold = config.regime_adx_weak_threshold
        detector.atr_high_percentile = config.regime_atr_high_percentile
        detector.atr_low_percentile = config.regime_atr_low_percentile
        detector.bb_wide_threshold = config.regime_bb_wide_threshold

        # Build regime map from frozen config
        regime_map = {MarketRegime(k): v for k, v in config.regime_map.items()}
        # When structure engine enabled, TRENDING regime uses trend_structure_v1
        if config.enable_structure_engine:
            regime_map[MarketRegime.TRENDING] = "trend_structure_v1"
        manager = StrategyManager(strategies, detector, regime_map=regime_map)

        # 4. Create independent shadow sessions/wallets/engines
        shadow_sessions: dict[str, Session] = {}
        shadow_wallets: dict[str, WalletEngine] = {}
        shadow_engines: dict[str, ShadowExecutionEngine] = {}
        for s in strategies:
            ss = self._create_execution_session()
            sw = WalletEngine(ss)
            sw.init_balance(SHADOW_BALANCE)
            shadow_sessions[s.strategy_id] = ss
            shadow_wallets[s.strategy_id] = sw
            shadow_engines[s.strategy_id] = ShadowExecutionEngine(s.strategy_id, ss)

        use_mtf = config.enable_structure_engine
        if use_mtf:
            builder = MultiTimeframeBuilder(
                df_5m, df_15m, df_1h,
                symbol=config.symbol,
                enable_structure=True,
            )
        else:
            builder = MarketStateBuilder(df_5m, config.symbol)
        # Trailing stop manager
        trailing_manager = None
        if config.trailing_stop_enabled:
            trailing_manager = TrailingStopManager()
            trailing_manager.enabled = True
            trailing_manager.trailing_atr_trigger = config.trailing_atr_trigger
            trailing_manager.trailing_atr_distance = config.trailing_atr_distance
            trailing_manager.breakeven_atr_trigger = config.breakeven_atr_trigger
            execution._trailing_manager = trailing_manager
            for se in shadow_engines.values():
                se._trailing_manager = trailing_manager

        intrabar = IntrabarSimulator(
            slippage_pct=config.slippage_pct,
            trailing_manager=trailing_manager,
        )

        # 5. Determine bar range
        first_bar = MarketStateBuilder.WINDOW_SIZE - 1
        if config.start_ts is not None:
            for i in range(first_bar, len(df_5m)):
                if int(df_5m.iloc[i]["timestamp"]) >= config.start_ts:
                    first_bar = max(first_bar, i)
                    break

        last_bar = len(df_5m) - 1
        if config.end_ts is not None:
            for i in range(last_bar, first_bar - 1, -1):
                if int(df_5m.iloc[i]["timestamp"]) <= config.end_ts:
                    last_bar = i
                    break

        # 6. Main loop
        cooldown_bars = 0
        equity_snapshots: list[tuple[int, float]] = []
        regime_history: list[dict] = []
        active_strategy_ids: set[str] = set()
        current_regime_str: str | None = None

        # Instrumentation counters
        inst_signals_generated: dict[str, int] = {}
        inst_signals_approved: dict[str, int] = {}
        inst_signals_rejected: dict[str, int] = {}
        inst_trades_active: dict[str, int] = {}
        inst_trades_shadow: dict[str, int] = {}
        inst_compression_true = 0
        inst_breakout_up = 0
        inst_breakout_down = 0
        inst_rejection_reasons: dict[str, int] = {}

        for bar_idx in range(first_bar, last_bar + 1):
            bar_ts = int(df_5m.iloc[bar_idx]["timestamp"])

            # A. FIRST: Intrabar simulation for OPEN positions (no lookahead)
            subcandles = loader.get_1m_subcandles(df_1m, bar_ts)
            if not subcandles.empty:
                close_reason = intrabar.simulate_bar(
                    subcandles, execution, shadow_engines,
                )
                if close_reason:
                    # Track win/loss for adaptive cooldown
                    if close_reason == "TP":
                        trade_limiter.record_win()
                    elif close_reason == "SL":
                        trade_limiter.record_loss()
                    cooldown_bars = trade_limiter.get_cooldown_bars()

            # B. Build MarketState (+ MTF context when enabled)
            mtf_context = None
            if use_mtf:
                market_state, mtf_context = builder.build(bar_idx)
            else:
                market_state = builder.build(bar_idx)

            if market_state is None:
                ws = wallet.get_state()
                equity_snapshots.append((bar_ts, ws.balance_total))
                continue

            # Instrumentation: track breakout/compression flags
            if market_state.volatility.compression:
                inst_compression_true += 1
            if market_state.structure.breakout_up:
                inst_breakout_up += 1
            if market_state.structure.breakout_down:
                inst_breakout_down += 1

            # C. Evaluate regime + signals
            regime_state, active_id, all_signals = manager.evaluate(
                market_state, mtf_context=mtf_context,
            )
            active_strategy_ids.add(active_id)
            current_regime_str = regime_state.regime.value
            regime_history.append({
                "timestamp": bar_ts,
                "regime": current_regime_str,
                "confidence": regime_state.confidence,
                "active_strategy": active_id,
            })

            # Instrumentation: count signals
            for sid, signal in all_signals.items():
                if signal is not None:
                    inst_signals_generated[sid] = inst_signals_generated.get(sid, 0) + 1

            # D. Active strategy execution
            if cooldown_bars > 0:
                cooldown_bars -= 1
            else:
                active_signal = all_signals.get(active_id)
                if active_signal and not execution.has_position():
                    # Trade limiter check
                    limiter_ok, limiter_reason = trade_limiter.can_trade(bar_ts)
                    if not limiter_ok:
                        inst_signals_rejected[active_id] = inst_signals_rejected.get(active_id, 0) + 1
                        inst_rejection_reasons[limiter_reason] = inst_rejection_reasons.get(limiter_reason, 0) + 1
                    else:
                        # Context filter check
                        filter_result = context_filter.evaluate(active_signal, mtf_context, market_state)
                        if not filter_result.passed:
                            inst_signals_rejected[active_id] = inst_signals_rejected.get(active_id, 0) + 1
                            for reason in filter_result.reasons:
                                inst_rejection_reasons[reason] = inst_rejection_reasons.get(reason, 0) + 1
                        else:
                            wallet_state = wallet.get_state()
                            result = risk.validate(active_signal, wallet_state)
                            if result.approved:
                                adjusted = apply_entry_slippage(
                                    result.order_plan, config.slippage_pct,
                                )
                                execution.open_position(adjusted, active_id, timestamp=bar_ts / 1000.0)
                                trade_limiter.record_trade(bar_ts)
                                inst_signals_approved[active_id] = inst_signals_approved.get(active_id, 0) + 1
                                inst_trades_active[active_id] = inst_trades_active.get(active_id, 0) + 1
                            else:
                                inst_signals_rejected[active_id] = inst_signals_rejected.get(active_id, 0) + 1
                                for reason in (result.rejection_reasons or []):
                                    short = reason.split(":")[0].strip() if ":" in reason else reason[:40]
                                    inst_rejection_reasons[short] = inst_rejection_reasons.get(short, 0) + 1

            # E. Shadow strategies
            for sid, signal in all_signals.items():
                if sid == active_id or signal is None:
                    continue
                shadow = shadow_engines.get(sid)
                sw = shadow_wallets.get(sid)
                if shadow and sw and not shadow.has_position():
                    shadow_ws = sw.get_state()
                    result = risk.validate(signal, shadow_ws)
                    if result.approved:
                        adjusted = apply_entry_slippage(
                            result.order_plan, config.slippage_pct,
                        )
                        shadow.open_position(adjusted, timestamp=bar_ts / 1000.0)
                        inst_signals_approved[sid] = inst_signals_approved.get(sid, 0) + 1
                        inst_trades_shadow[sid] = inst_trades_shadow.get(sid, 0) + 1
                    else:
                        inst_signals_rejected[sid] = inst_signals_rejected.get(sid, 0) + 1
                        for reason in (result.rejection_reasons or []):
                            short = reason.split(":")[0].strip() if ":" in reason else reason[:40]
                            inst_rejection_reasons[short] = inst_rejection_reasons.get(short, 0) + 1

            # F. Equity snapshot
            ws = wallet.get_state()
            equity_snapshots.append((bar_ts, ws.balance_total))

        # 7. Force-close open positions at last price
        last_close = float(df_5m.iloc[last_bar]["close"])
        last_ts = float(df_5m.iloc[last_bar]["timestamp"]) / 1000.0

        if execution.has_position():
            pos = execution.position
            exit_price = apply_exit_slippage(
                last_close, pos.direction, config.slippage_pct,
            )
            execution.close_position("END_OF_DATA", exit_price, last_ts)

        for sid, shadow in shadow_engines.items():
            if shadow.has_position():
                pos = shadow.position
                exit_price = apply_exit_slippage(
                    last_close, pos.direction, config.slippage_pct,
                )
                shadow.close_position("END_OF_DATA", exit_price, last_ts)

        # 8. Collect trades
        active_trade_records = execution.get_recent_trades(limit=100_000)
        shadow_trade_records: list = []
        for shadow in shadow_engines.values():
            shadow_trade_records.extend(shadow.get_recent_trades(limit=100_000))

        # Convert to BacktestTrade
        trades = [
            BacktestTrade(
                trade_id=t.trade_id,
                strategy_id=t.strategy_id or "",
                regime=None,
                direction=t.direction,
                entry_ts=t.open_ts,
                exit_ts=t.close_ts,
                entry_price=t.entry_price,
                exit_price=t.exit_price,
                size_units=t.size_units,
                notional_usd=t.notional_usd,
                pnl_usd=t.pnl_usd,
                fees_usd=t.fees_usd,
                stop_price=t.stop_price,
                close_reason=t.close_reason,
            )
            for t in active_trade_records
        ]
        shadow_trades = [
            BacktestTrade(
                trade_id=t.trade_id,
                strategy_id=t.strategy_id or "",
                regime=None,
                direction=t.direction,
                entry_ts=t.open_ts,
                exit_ts=t.close_ts,
                entry_price=t.entry_price,
                exit_price=t.exit_price,
                size_units=t.size_units,
                notional_usd=t.notional_usd,
                pnl_usd=t.pnl_usd,
                fees_usd=t.fees_usd,
                stop_price=t.stop_price,
                close_reason=t.close_reason,
            )
            for t in shadow_trade_records
        ]

        # 9. Compute metrics
        equity_curve = compute_equity_curve(equity_snapshots)

        first_price = float(df_5m.iloc[first_bar]["close"])
        last_price = last_close
        end_balance = wallet.get_state().balance_total
        total_bars = last_bar - first_bar + 1
        duration_hours = (
            (int(df_5m.iloc[last_bar]["timestamp"]) - int(df_5m.iloc[first_bar]["timestamp"]))
            / 3_600_000
        )

        metrics = compute_metrics(
            trades, equity_curve,
            config.initial_balance, end_balance,
            first_price, last_price,
            total_bars, duration_hours,
        )

        # Regime distribution
        regime_counts: dict[str, int] = {}
        for rh in regime_history:
            r = rh["regime"]
            regime_counts[r] = regime_counts.get(r, 0) + 1
        total_regime_bars = sum(regime_counts.values()) or 1
        metrics.regime_distribution = {
            r: round(c / total_regime_bars * 100, 2)
            for r, c in regime_counts.items()
        }

        breakdown = compute_strategy_breakdown(
            trades, shadow_trades, active_strategy_ids,
        )

        # Build instrumentation stats
        instrumentation = InstrumentationStats(
            signals_generated=inst_signals_generated,
            signals_approved=inst_signals_approved,
            signals_rejected=inst_signals_rejected,
            trades_opened_active=inst_trades_active,
            trades_opened_shadow=inst_trades_shadow,
            compression_true_count=inst_compression_true,
            breakout_up_count=inst_breakout_up,
            breakout_down_count=inst_breakout_down,
            rejection_reasons=dict(
                sorted(inst_rejection_reasons.items(), key=lambda x: -x[1])[:10]
            ),
        )

        # Close in-memory sessions
        active_session.close()
        for ss in shadow_sessions.values():
            ss.close()

        # Persist trades to main DB
        self._persist_trades(run_id, trades, shadow_trades, regime_history)

        return BacktestReport(
            id=run_id,
            config=config,
            metrics=metrics,
            equity_curve=equity_curve,
            strategy_breakdown=breakdown,
            regime_history=regime_history,
            instrumentation=instrumentation,
            status="completed",
        )

    # ------------------------------------------------------------------
    # In-memory DB helpers
    # ------------------------------------------------------------------

    def _create_execution_session(self) -> Session:
        """Create an in-memory SQLite DB with all tables + seed risk settings."""
        engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(engine)
        factory = sessionmaker(bind=engine)
        session = factory()

        config = self.config
        session.add(RiskSettingsRow(
            capital_per_trade_usd=config.capital_per_trade,
            fee_rate_percent=config.fee_rate_pct,
            slippage_percent=config.slippage_pct,
            min_rr=config.min_rr,
            max_one_position=True,
            allow_trade_if_profit_gt_fees=True,
            leverage=config.leverage,
        ))
        session.commit()
        return session

    # ------------------------------------------------------------------
    # Persistence helpers
    # ------------------------------------------------------------------

    def _persist_running(self, run_id: str):
        if self.persist_session is None:
            return
        row = BacktestRunRow(
            id=run_id,
            created_at=_time.time(),
            status="running",
            config_json=self.config.model_dump_json(),
            symbol=self.config.symbol,
            timeframe=self.config.timeframe,
            start_ts=self.config.start_ts,
            end_ts=self.config.end_ts,
        )
        self.persist_session.add(row)
        self.persist_session.commit()

    def _persist_completed(self, run_id: str, report: BacktestReport):
        if self.persist_session is None:
            return
        row = self.persist_session.query(BacktestRunRow).get(run_id)
        if row is None:
            return
        row.status = "completed"
        row.metrics_json = report.metrics.model_dump_json() if report.metrics else None
        row.equity_json = json.dumps([ep.model_dump() for ep in report.equity_curve])
        row.regime_json = json.dumps(report.regime_history)
        row.instrumentation_json = report.instrumentation.model_dump_json() if report.instrumentation else None
        # Update actual start/end timestamps from data
        if report.equity_curve:
            row.start_ts = report.equity_curve[0].timestamp
            row.end_ts = report.equity_curve[-1].timestamp
        self.persist_session.commit()

    def _persist_failed(self, run_id: str, error: str):
        if self.persist_session is None:
            return
        row = self.persist_session.query(BacktestRunRow).get(run_id)
        if row is None:
            return
        row.status = "failed"
        row.error = error
        self.persist_session.commit()

    def _persist_trades(
        self,
        run_id: str,
        trades: list[BacktestTrade],
        shadow_trades: list[BacktestTrade],
        regime_history: list[dict],
    ):
        if self.persist_session is None:
            return

        # Build regime lookup: timestamp → regime string
        regime_lookup: dict[int, str] = {}
        for rh in regime_history:
            regime_lookup[rh["timestamp"]] = rh["regime"]

        def _find_regime(entry_ts: float | None) -> str | None:
            if entry_ts is None:
                return None
            entry_ms = int(entry_ts * 1000)
            # Find closest regime timestamp <= entry_ms
            best_ts = None
            for ts in regime_lookup:
                if ts <= entry_ms and (best_ts is None or ts > best_ts):
                    best_ts = ts
            return regime_lookup.get(best_ts) if best_ts is not None else None

        for t in trades:
            regime = _find_regime(t.entry_ts)
            self.persist_session.add(BacktestTradeRow(
                run_id=run_id,
                trade_id=t.trade_id,
                strategy_id=t.strategy_id,
                regime=regime,
                direction=t.direction,
                entry_ts=t.entry_ts,
                exit_ts=t.exit_ts,
                entry_price=t.entry_price,
                exit_price=t.exit_price,
                size_units=t.size_units,
                notional_usd=t.notional_usd,
                pnl_usd=t.pnl_usd,
                fees_usd=t.fees_usd,
                stop_price=t.stop_price,
                close_reason=t.close_reason,
            ))

        for t in shadow_trades:
            regime = _find_regime(t.entry_ts)
            self.persist_session.add(BacktestShadowTradeRow(
                run_id=run_id,
                trade_id=t.trade_id,
                strategy_id=t.strategy_id,
                regime=regime,
                direction=t.direction,
                entry_ts=t.entry_ts,
                exit_ts=t.exit_ts,
                entry_price=t.entry_price,
                exit_price=t.exit_price,
                size_units=t.size_units,
                notional_usd=t.notional_usd,
                pnl_usd=t.pnl_usd,
                fees_usd=t.fees_usd,
                stop_price=t.stop_price,
                close_reason=t.close_reason,
            ))

        self.persist_session.commit()
