"""Multi-Currency Settlement Reconciliation & Regional AI Unit Economics (GCO-08, GCO-09, TGCO08/09)."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal


@dataclass(frozen=True)
class FxSnapshot:
    snapshot_id: str
    base_currency: str
    quote_currency: str
    rate: Decimal
    effective_at: str


class SettlementAndUnitEconomicsService:
    """Deterministic idempotent settlement ledger (Decimal/integer math) & regional FinOps sensitivity."""

    def __init__(self) -> None:
        self._fx: dict[tuple[str, str], FxSnapshot] = {}
        self._settled_events: set[str] = set()
        self._balances_minor: dict[str, int] = {}

    def register_fx(self, snap: FxSnapshot) -> None:
        self._fx[(snap.base_currency.upper(), snap.quote_currency.upper())] = snap

    def record_settlement(
        self,
        *,
        event_id: str,
        currency: str,
        gross_minor: int,
        fee_minor: int,
        tax_minor: int,
        refund_minor: int = 0,
    ) -> dict[str, object]:
        if event_id in self._settled_events:
            return {"status": "DUPLICATE_IGNORED", "net_balance_minor": self._balances_minor.get(currency, 0)}
        self._settled_events.add(event_id)
        net_minor = gross_minor - fee_minor - tax_minor - refund_minor
        self._balances_minor[currency] = self._balances_minor.get(currency, 0) + net_minor
        return {
            "status": "SETTLED",
            "currency": currency,
            "net_delta_minor": net_minor,
            "net_balance_minor": self._balances_minor[currency],
        }

    def convert_reporting_amount(self, *, amount_minor: int, from_currency: str, to_currency: str) -> int:
        if from_currency.upper() == to_currency.upper():
            return amount_minor
        snap = self._fx[(from_currency.upper(), to_currency.upper())]
        converted = (Decimal(amount_minor) * snap.rate).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
        return int(converted)

    def simulate_regional_unit_economics(
        self,
        *,
        market_code: str,
        active_users: int,
        price_minor: int,
        channel_fee_bps: int,
        ai_cost_per_user_minor: int,
        support_cost_per_user_minor: int,
    ) -> dict[str, dict[str, int]]:
        """Produce low/base/high conversion sensitivity without using health traits in pricing (TGCO09)."""
        scenarios = {"low": Decimal("0.05"), "base": Decimal("0.08"), "high": Decimal("0.20")}
        out: dict[str, dict[str, int]] = {}
        for name, conv_rate in scenarios.items():
            paid_users = int(Decimal(active_users) * conv_rate)
            gross_rev = paid_users * price_minor
            channel_fee = (gross_rev * channel_fee_bps) // 10000
            ai_cost = active_users * ai_cost_per_user_minor
            support_cost = paid_users * support_cost_per_user_minor
            net_contribution = gross_rev - channel_fee - ai_cost - support_cost
            out[name] = {
                "paid_users": paid_users,
                "gross_revenue_minor": gross_rev,
                "channel_fee_minor": channel_fee,
                "ai_cost_minor": ai_cost,
                "support_cost_minor": support_cost,
                "net_contribution_minor": net_contribution,
            }
        return out
