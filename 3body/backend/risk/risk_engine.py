"""Risk engine V1 — validates trade plans against risk rules."""

import logging
import time

from sqlalchemy.orm import Session

from backend.db.models import RiskSettingsRow
from backend.models.risk_models import (
    Direction,
    RiskSettings,
    RiskSettingsUpdate,
    TradePlan,
    OrderPlan,
    RiskValidationResult,
)
from backend.models.wallet_models import WalletState

logger = logging.getLogger(__name__)


class RiskEngine:
    """Validates TradePlans and produces OrderPlans or rejections."""

    def __init__(self, session: Session):
        self.session = session

    def get_settings(self) -> RiskSettings:
        row = self._get_row()
        return RiskSettings(
            capital_per_trade_usd=row.capital_per_trade_usd,
            fee_rate_percent=row.fee_rate_percent,
            slippage_percent=row.slippage_percent,
            min_rr=row.min_rr,
            max_one_position=row.max_one_position,
            allow_trade_if_profit_gt_fees=row.allow_trade_if_profit_gt_fees,
            leverage=row.leverage,
        )

    def update_settings(self, new: RiskSettingsUpdate) -> RiskSettings:
        row = self._get_row()
        for field, value in new.model_dump(exclude_none=True).items():
            setattr(row, field, value)
        row.updated_at = time.time()
        self.session.commit()
        logger.info("Risk settings updated")
        return self.get_settings()

    def validate(
        self, plan: TradePlan, wallet: WalletState
    ) -> RiskValidationResult:
        """Validate a TradePlan against risk rules and wallet state."""
        settings = self.get_settings()
        reasons: list[str] = []

        # 1. Entry/stop/tp coherence
        if plan.direction == Direction.LONG:
            if plan.stop_price >= plan.entry_price:
                reasons.append("LONG: stop must be below entry")
            if plan.take_profit_price <= plan.entry_price:
                reasons.append("LONG: take-profit must be above entry")
        else:
            if plan.stop_price <= plan.entry_price:
                reasons.append("SHORT: stop must be above entry")
            if plan.take_profit_price >= plan.entry_price:
                reasons.append("SHORT: take-profit must be below entry")

        if reasons:
            return RiskValidationResult(approved=False, rejection_reasons=reasons)

        # 2. Risk/reward
        risk_per_unit = abs(plan.entry_price - plan.stop_price)
        reward_per_unit = abs(plan.take_profit_price - plan.entry_price)

        if risk_per_unit == 0:
            reasons.append("Risk per unit is zero (entry == stop)")
            return RiskValidationResult(approved=False, rejection_reasons=reasons)

        rr = reward_per_unit / risk_per_unit

        if rr < settings.min_rr:
            reasons.append(
                f"R:R too low: {rr:.2f} < minimum {settings.min_rr:.2f}"
            )

        # 3. Position sizing — leverage amplifies notional exposure
        # capital_per_trade = margin the user risks (e.g. 20$)
        # notional = capital × leverage = actual market exposure (e.g. 20$ × 40 = 800$)
        # size_units = notional / entry_price = position in base asset (BTC)
        # margin_required = capital_per_trade (what's locked from wallet)
        notional = settings.capital_per_trade_usd * settings.leverage
        size_units = notional / plan.entry_price
        margin_required = settings.capital_per_trade_usd

        # 4. Fee estimation (round-trip on notional, deducted once at close)
        fees_est = notional * settings.fee_rate_percent * 2 / 100

        # 5. Profit vs fees check
        profit_est = reward_per_unit * size_units
        if settings.allow_trade_if_profit_gt_fees and profit_est <= fees_est:
            reasons.append(
                f"Estimated profit ({profit_est:.4f}) <= estimated fees ({fees_est:.4f})"
            )

        # 6. Margin check (reserve margin, not full notional)
        if wallet.balance_available < margin_required:
            reasons.append(
                f"Insufficient margin: need {margin_required:.2f}, "
                f"available {wallet.balance_available:.2f}"
            )

        # 7. Open position check
        if settings.max_one_position and wallet.has_open_position:
            reasons.append("Already has an open position (max_one_position=true)")

        if reasons:
            return RiskValidationResult(approved=False, rejection_reasons=reasons)

        order = OrderPlan(
            direction=plan.direction,
            entry_price=plan.entry_price,
            stop_price=plan.stop_price,
            take_profit_price=plan.take_profit_price,
            size_units=round(size_units, 8),
            notional_usd=round(notional, 2),
            margin_required=round(margin_required, 2),
            fees_estimated=round(fees_est, 4),
            risk_reward=round(rr, 4),
            risk_per_unit=round(risk_per_unit, 2),
            reward_per_unit=round(reward_per_unit, 2),
        )

        logger.info(
            "Trade plan approved: %s entry=%.2f rr=%.2f size=%.6f",
            plan.direction.value, plan.entry_price, rr, size_units,
        )
        return RiskValidationResult(approved=True, order_plan=order)

    def _get_row(self) -> RiskSettingsRow:
        return self.session.query(RiskSettingsRow).first()
