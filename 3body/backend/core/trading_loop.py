"""Trading loop — orchestrates manager → risk → execution pipeline with shadow mode."""

import logging
import time

from backend.config import MIN_BARS_BETWEEN_TRADES
from backend.models.market_state import MarketState
from backend.models.wallet_models import WalletState
from backend.strategies.manager import StrategyManager
from backend.risk.risk_engine import RiskEngine
from backend.execution.execution_engine import ExecutionEngine
from backend.execution.shadow_engine import ShadowExecutionEngine
from backend.wallet.wallet_engine import WalletEngine
from backend.filters.context_filter import ContextFilter
from backend.filters.trade_limiter import TradeLimiter

logger = logging.getLogger(__name__)

# Virtual wallet for shadow validation — unlimited balance, no position block
_SHADOW_WALLET = WalletState(
    balance_total=1_000_000.0,
    balance_available=1_000_000.0,
    balance_reserved=0.0,
    has_open_position=False,
    updated_at=0.0,
)


class TradingLoop:
    """Coordinator: regime detection, active execution, and shadow tracking."""

    def __init__(
        self,
        manager: StrategyManager,
        risk_engine: RiskEngine,
        execution_engine: ExecutionEngine,
        wallet_engine: WalletEngine,
        shadow_engines: dict[str, ShadowExecutionEngine] | None = None,
        context_filter: ContextFilter | None = None,
        trade_limiter: TradeLimiter | None = None,
    ):
        self.manager = manager
        self.risk_engine = risk_engine
        self.execution = execution_engine
        self.wallet = wallet_engine
        self.shadow_engines = shadow_engines or {}
        self.context_filter = context_filter
        self.trade_limiter = trade_limiter
        self._cooldown_bars: int = 0  # bars remaining before next active trade
        self._daily_pnl: float = 0.0
        self._daily_loss_limit: float = -500.0  # stop trading if daily loss exceeds
        self._last_day_key: int = 0

    async def on_candle_close(self, market_state: MarketState, mtf_context=None):
        """Called on every 5m candle close."""
        # Reset daily PnL tracker at day boundary
        current_day = int(time.time()) // 86400
        if current_day != self._last_day_key:
            self._daily_pnl = 0.0
            self._last_day_key = current_day

        # 1. Evaluate regime + all strategy signals
        regime_state, active_id, all_signals = self.manager.evaluate(
            market_state, mtf_context=mtf_context,
        )

        # 2. Active strategy execution (real wallet) — always first
        if self._cooldown_bars > 0:
            self._cooldown_bars -= 1
            logger.info("Cooldown active: %d bar(s) remaining", self._cooldown_bars)
        elif self._daily_pnl <= self._daily_loss_limit:
            logger.warning(
                "Daily loss limit reached (%.2f <= %.2f), skipping",
                self._daily_pnl, self._daily_loss_limit,
            )
        else:
            active_signal = all_signals.get(active_id)
            if active_signal and not self.execution.has_position():
                # Context filter check
                if self.context_filter is not None:
                    filter_result = self.context_filter.evaluate(
                        active_signal, mtf_context, market_state,
                    )
                    if not filter_result.passed:
                        logger.info("Context filter blocked: %s", filter_result.reasons)
                        active_signal = None

                # Trade limiter check
                if active_signal is not None and self.trade_limiter is not None:
                    ts_ms = int(time.time() * 1000)
                    allowed, reason = self.trade_limiter.can_trade(ts_ms)
                    if not allowed:
                        logger.info("Trade limiter blocked: %s", reason)
                        active_signal = None

                if active_signal is not None:
                    wallet_state = self.wallet.get_state()
                    result = self.risk_engine.validate(active_signal, wallet_state)

                    if result.approved:
                        position = self.execution.open_position(
                            result.order_plan, active_id
                        )
                        logger.info(
                            "ACTIVE position opened: %s %s entry=%.2f rr=%.2f",
                            position.direction.value, position.trade_id,
                            position.entry_price, position.risk_reward,
                        )
                        if self.trade_limiter is not None:
                            self.trade_limiter.record_trade(int(time.time() * 1000))
                    else:
                        logger.info("Active trade rejected: %s", result.rejection_reasons)

        # 3. Shadow strategies (all non-active with signal)
        # Virtual wallet: unlimited balance, no position flag — never blocks
        for sid, signal in all_signals.items():
            if sid == active_id or signal is None:
                continue
            shadow = self.shadow_engines.get(sid)
            if shadow and not shadow.has_position():
                result = self.risk_engine.validate(signal, _SHADOW_WALLET)
                if result.approved:
                    shadow.open_position(result.order_plan)

    def on_tick(self, price: float, timestamp: float):
        """Called on every ticker update — forward to all engines.

        Note: Binance sends timestamps in milliseconds. Normalise to seconds
        for consistency with open_position (which uses time.time()).
        """
        if timestamp > 1e12:
            timestamp = timestamp / 1000.0
        # Real engine — always processed first
        reason = self.execution.update_on_tick(price, timestamp)
        if reason:
            logger.info("ACTIVE position closed by %s at price %.2f", reason, price)
            # Track daily PnL and use adaptive cooldown
            trades = self.execution.get_recent_trades(limit=1)
            if trades:
                pnl = trades[0].pnl_usd or 0.0
                self._daily_pnl += pnl
                if self.trade_limiter is not None:
                    if pnl >= 0:
                        self.trade_limiter.record_win()
                    else:
                        self.trade_limiter.record_loss()
                    self._cooldown_bars = self.trade_limiter.get_cooldown_bars()
                else:
                    self._cooldown_bars = MIN_BARS_BETWEEN_TRADES
            else:
                self._cooldown_bars = MIN_BARS_BETWEEN_TRADES

        # Shadow engines
        for sid, shadow in self.shadow_engines.items():
            shadow_reason = shadow.update_on_tick(price, timestamp)
            if shadow_reason:
                logger.info(
                    "Shadow [%s] closed by %s at price %.2f",
                    sid, shadow_reason, price,
                )
