"""Tests for trade limiter."""

from backend.filters.trade_limiter import TradeLimiter


class TestTradeLimiter:
    def test_max_daily_trades(self):
        """Should block trades after max_trades_per_day is reached."""
        limiter = TradeLimiter()
        limiter.max_trades_per_day = 3

        ts = 86_400_000  # day 1, ms
        for _ in range(3):
            ok, _ = limiter.can_trade(ts)
            assert ok is True
            limiter.record_trade(ts)

        ok, reason = limiter.can_trade(ts)
        assert ok is False
        assert "MAX_DAILY" in reason

    def test_new_day_resets_count(self):
        """Trades on a new day should not be blocked by previous day."""
        limiter = TradeLimiter()
        limiter.max_trades_per_day = 2

        day1_ts = 86_400_000
        limiter.record_trade(day1_ts)
        limiter.record_trade(day1_ts)
        ok, _ = limiter.can_trade(day1_ts)
        assert ok is False

        day2_ts = 2 * 86_400_000
        ok, _ = limiter.can_trade(day2_ts)
        assert ok is True

    def test_adaptive_cooldown(self):
        """Cooldown should increase with consecutive losses."""
        limiter = TradeLimiter()
        limiter.base_cooldown = 2
        assert limiter.get_cooldown_bars() == 2  # no losses

        limiter.record_loss()
        assert limiter.get_cooldown_bars() == 3  # +1

        limiter.record_loss()
        assert limiter.get_cooldown_bars() == 4  # +2 (capped at base)

        limiter.record_loss()
        assert limiter.get_cooldown_bars() == 4  # still capped at base

        limiter.record_win()
        assert limiter.get_cooldown_bars() == 2  # reset

    def test_reentry_lockout(self):
        """Same signal key should be blocked within lockout bars."""
        limiter = TradeLimiter()
        key = "LONG_trend_following_v1"

        ok, _ = limiter.check_reentry(key, bar_idx=10, lockout_bars=3)
        assert ok is True

        limiter.mark_signal(key, bar_idx=10)

        ok, reason = limiter.check_reentry(key, bar_idx=11, lockout_bars=3)
        assert ok is False
        assert "REENTRY_LOCKOUT" in reason

        ok, _ = limiter.check_reentry(key, bar_idx=13, lockout_bars=3)
        assert ok is True
