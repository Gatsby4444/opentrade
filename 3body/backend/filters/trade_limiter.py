"""Trade limiter — enforces max trades per day, adaptive cooldown, re-entry lockout."""


class TradeLimiter:
    """Controls over-trading via daily limits and adaptive cooldown.

    - max_trades_per_day: hard cap on trades within a UTC day
    - adaptive cooldown: base + min(consecutive_losses, base) bars
    - re-entry lockout: same signal key blocked within N bars
    """

    MS_PER_DAY = 86_400_000  # milliseconds in a day

    def __init__(self):
        self.max_trades_per_day = 5
        self.base_cooldown = 1
        self._daily_counts: dict[int, int] = {}  # day_key → count
        self._consecutive_losses = 0
        self._reentry_map: dict[str, int] = {}  # signal_key → last_bar_idx

    def apply_settings(self, settings) -> None:
        self.max_trades_per_day = getattr(settings, "max_trades_per_day", 5)
        self.base_cooldown = getattr(settings, "cooldown_bars", 1)

    def _day_key(self, timestamp_ms: int) -> int:
        """Convert ms timestamp to a UTC day key."""
        return timestamp_ms // self.MS_PER_DAY

    def can_trade(self, timestamp_ms: int) -> tuple[bool, str]:
        """Check if a new trade is allowed at this timestamp.

        Returns (allowed, reason).
        """
        day = self._day_key(timestamp_ms)
        count = self._daily_counts.get(day, 0)
        if count >= self.max_trades_per_day:
            return False, f"MAX_DAILY_TRADES_{self.max_trades_per_day}"
        return True, ""

    def record_trade(self, timestamp_ms: int) -> None:
        """Record that a trade was opened."""
        day = self._day_key(timestamp_ms)
        self._daily_counts[day] = self._daily_counts.get(day, 0) + 1

    def record_loss(self) -> None:
        """Record a losing trade (increases adaptive cooldown)."""
        self._consecutive_losses += 1

    def record_win(self) -> None:
        """Record a winning trade (resets consecutive losses)."""
        self._consecutive_losses = 0

    def get_cooldown_bars(self) -> int:
        """Adaptive cooldown: base + min(consecutive_losses, base)."""
        extra = min(self._consecutive_losses, self.base_cooldown)
        return self.base_cooldown + extra

    def check_reentry(self, signal_key: str, bar_idx: int, lockout_bars: int = 3) -> tuple[bool, str]:
        """Block re-entry of same signal within lockout_bars.

        Returns (allowed, reason).
        """
        last = self._reentry_map.get(signal_key)
        if last is not None and (bar_idx - last) < lockout_bars:
            return False, f"REENTRY_LOCKOUT_{signal_key}"
        return True, ""

    def mark_signal(self, signal_key: str, bar_idx: int) -> None:
        """Mark that a signal was acted on at bar_idx."""
        self._reentry_map[signal_key] = bar_idx

    def reset(self) -> None:
        """Reset all state (useful for backtesting)."""
        self._daily_counts.clear()
        self._consecutive_losses = 0
        self._reentry_map.clear()
