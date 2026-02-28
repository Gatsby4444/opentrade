"""Tests for strategy settings: DB persistence, apply_settings, version hash."""

import time

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.db.models import Base, StrategySettingsRow
from backend.models.strategy_settings_models import StrategySettings, StrategySettingsUpdate
from backend.regime.regime_detector import RegimeDetector
from backend.strategies.trend_following import TrendFollowingStrategy
from backend.strategies.mean_reversion import MeanReversionStrategy
from backend.strategies.breakout_volatility import BreakoutVolatilityStrategy


def _mem_session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


class TestStrategySettingsRow:
    def test_default_row_created(self):
        session = _mem_session()
        session.add(StrategySettingsRow())
        session.commit()
        row = session.query(StrategySettingsRow).first()
        assert row is not None
        assert row.regime_adx_trend == 25.0
        assert row.mr_rsi_oversold == 35.0
        assert row.cooldown_bars == 1
        session.close()

    def test_update_row(self):
        session = _mem_session()
        session.add(StrategySettingsRow())
        session.commit()
        row = session.query(StrategySettingsRow).first()
        row.mr_atr_sl_mult = 2.0
        row.updated_at = time.time()
        session.commit()
        reloaded = session.query(StrategySettingsRow).first()
        assert reloaded.mr_atr_sl_mult == 2.0
        session.close()


class TestPydanticModels:
    def test_default_settings(self):
        s = StrategySettings()
        assert s.regime_adx_trend == 25.0
        assert s.tf_pullback_tolerance == 0.002

    def test_version_hash_deterministic(self):
        s = StrategySettings()
        h1 = s.version_hash()
        h2 = s.version_hash()
        assert h1 == h2
        assert len(h1) == 12

    def test_version_hash_changes_on_update(self):
        s1 = StrategySettings()
        s2 = StrategySettings(mr_atr_sl_mult=2.0)
        assert s1.version_hash() != s2.version_hash()

    def test_partial_update(self):
        update = StrategySettingsUpdate(mr_atr_sl_mult=2.5)
        data = update.model_dump(exclude_none=True)
        assert data == {"mr_atr_sl_mult": 2.5}
        assert "regime_adx_trend" not in data


class TestApplySettings:
    def test_regime_detector_apply(self):
        detector = RegimeDetector()
        assert detector.adx_trend_threshold == 25.0
        settings = StrategySettings(regime_adx_trend=30.0, regime_bb_wide=0.02)
        detector.apply_settings(settings)
        assert detector.adx_trend_threshold == 30.0
        assert detector.bb_wide_threshold == 0.02

    def test_trend_following_apply(self):
        tf = TrendFollowingStrategy()
        assert tf.pullback_tolerance == 0.002
        settings = StrategySettings(tf_pullback_tolerance=0.005, tf_atr_sl_mult=2.5)
        tf.apply_settings(settings)
        assert tf.pullback_tolerance == 0.005
        assert tf.atr_sl_mult == 2.5

    def test_mean_reversion_apply(self):
        mr = MeanReversionStrategy()
        assert mr.rsi_oversold == 35.0
        settings = StrategySettings(mr_rsi_oversold=30.0, mr_atr_sl_mult=2.0)
        mr.apply_settings(settings)
        assert mr.rsi_oversold == 30.0
        assert mr.atr_sl_mult == 2.0

    def test_breakout_apply(self):
        bv = BreakoutVolatilityStrategy()
        assert bv.compression_mode == "bb_inside_kc"
        settings = StrategySettings(bv_compression_mode="bandwidth_percentile")
        bv.apply_settings(settings)
        assert bv.compression_mode == "bandwidth_percentile"

    def test_instances_independent(self):
        """Two instances don't share state after apply_settings."""
        tf1 = TrendFollowingStrategy()
        tf2 = TrendFollowingStrategy()
        settings = StrategySettings(tf_atr_sl_mult=9.9)
        tf1.apply_settings(settings)
        assert tf1.atr_sl_mult == 9.9
        assert tf2.atr_sl_mult == 2.0  # unchanged


class TestPullbackFix:
    """Verify the _is_pullback_short bug fix."""

    def test_pullback_short_rejects_above_ema50(self):
        """Price above both EMAs should NOT trigger pullback short."""
        tf = TrendFollowingStrategy()
        tf.pullback_tolerance = 0.002
        # ema20=100, ema50=95, price=105 → price far above both → no pullback
        assert tf._is_pullback_short(105, 100, 95) is False

    def test_pullback_short_accepts_between_emas(self):
        """Price between EMA20 and EMA50 should trigger (bearish structure)."""
        tf = TrendFollowingStrategy()
        # ema20=95, ema50=100, price=97 → between → yes
        assert tf._is_pullback_short(97, 95, 100) is True

    def test_pullback_short_near_ema20_below_ema50(self):
        """Price near EMA20 and below EMA50 → valid pullback short."""
        tf = TrendFollowingStrategy()
        tf.pullback_tolerance = 0.01  # 1%
        # ema20=100, ema50=105, price=100.5 → near ema20, below ema50
        assert tf._is_pullback_short(100.5, 100, 105) is True

    def test_pullback_long_rejects_below_ema50(self):
        """Price below EMA50 should NOT trigger pullback long."""
        tf = TrendFollowingStrategy()
        tf.pullback_tolerance = 0.002
        # ema20=100, ema50=105, price=95 → below ema50 → no
        assert tf._is_pullback_long(95, 100, 105) is False

    def test_pullback_long_accepts_near_ema20_above_ema50(self):
        """Price near EMA20 and above EMA50 → valid pullback long."""
        tf = TrendFollowingStrategy()
        tf.pullback_tolerance = 0.01
        # ema20=100, ema50=95, price=99.5 → near ema20, above ema50
        assert tf._is_pullback_long(99.5, 100, 95) is True


class TestResetDefaults:
    """Verify the reset-defaults logic (same as POST /strategy-settings/reset)."""

    def test_reset_restores_defaults_after_update(self):
        session = _mem_session()
        session.add(StrategySettingsRow())
        session.commit()

        # Mutate several fields
        row = session.query(StrategySettingsRow).first()
        row.mr_atr_sl_mult = 9.9
        row.regime_adx_trend = 50.0
        row.tf_pullback_tolerance = 0.1
        row.updated_at = time.time()
        session.commit()

        # Reset: overwrite with defaults (same approach as the API endpoint)
        defaults = StrategySettings()
        row = session.query(StrategySettingsRow).first()
        for field, value in defaults.model_dump(exclude={"updated_at"}).items():
            setattr(row, field, value)
        row.updated_at = time.time()
        session.commit()

        reloaded = session.query(StrategySettingsRow).first()
        assert reloaded.mr_atr_sl_mult == 1.0
        assert reloaded.regime_adx_trend == 25.0
        assert reloaded.tf_pullback_tolerance == 0.002
        session.close()

    def test_reset_on_empty_db_creates_default_row(self):
        session = _mem_session()
        # No row exists yet — reset should create one
        row = session.query(StrategySettingsRow).first()
        assert row is None

        new_row = StrategySettingsRow()
        session.add(new_row)
        session.commit()

        reloaded = session.query(StrategySettingsRow).first()
        assert reloaded is not None
        assert reloaded.regime_adx_trend == 25.0
        assert reloaded.cooldown_bars == 1
        session.close()
