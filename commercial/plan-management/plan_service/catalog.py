"""Versioned Multi-Tier Product Catalog & Grandfathering (MTS-01/02/08, TMTS01/02)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from entitlement_contracts.models import FeatureGrant, PlanVersion


class StaleRevisionConflict(RuntimeError):
    """Raised on concurrent stale plan edit (409)."""


@dataclass(frozen=True)
class RegionalOffer:
    plan_id: str
    revision: int
    market_code: str
    currency: str
    minor_unit_exponent: int
    price_minor_units: int
    storefront_product_id: str


class CommercialCatalogService:
    """Arbitrary configurable plan IDs & immutable versions without hardcoded tier enums."""

    def __init__(self) -> None:
        self._plans: dict[tuple[str, int], PlanVersion] = {}
        self._regional_prices: dict[tuple[str, str, int], RegionalOffer] = {}
        self._known_features: set[str] = {
            "baseline.read",
            "briefing.daily",
            "forecast.basic",
            "companion.ask",
            "history.analysis",
            "forecast.advanced",
            "relationships.advanced",
            "reports.custom",
            "scenario.explore",
            "medication.reminder",
            "adherence.analytics",
            "data.rights",
            "urgent.guidance",
            "ecg.interpretation",
        }

    def seed_default_catalog(self, now: datetime | None = None) -> None:
        """Seed Free, Plus, Premium, Elite synthetic catalog (Ch. 31, p. 73)."""
        ts = now or datetime.now(timezone.utc)
        end = ts + timedelta(days=365)

        def grants(keys: list[tuple[str, int | None]]) -> list[FeatureGrant]:
            return [
                FeatureGrant(feature_key=k, quota=q, valid_from=ts - timedelta(days=1), valid_to=end)
                for k, q in keys
            ]

        tiers = [
            ("free", 1, [("baseline.read", None), ("briefing.daily", None), ("forecast.basic", None), ("companion.ask", 10), ("medication.reminder", None)], {"IN": ("INR", 2, 0), "US": ("USD", 2, 0), "JP": ("JPY", 0, 0)}),
            ("plus", 1, [("baseline.read", None), ("briefing.daily", None), ("forecast.basic", None), ("companion.ask", 50), ("history.analysis", None), ("forecast.advanced", None), ("medication.reminder", None)], {"IN": ("INR", 2, 29900), "US": ("USD", 2, 499), "JP": ("JPY", 0, 700)}),
            ("premium", 1, [("baseline.read", None), ("briefing.daily", None), ("forecast.basic", None), ("companion.ask", 150), ("history.analysis", None), ("forecast.advanced", None), ("relationships.advanced", None), ("reports.custom", None), ("medication.reminder", None), ("adherence.analytics", None)], {"IN": ("INR", 2, 59900), "US": ("USD", 2, 999), "JP": ("JPY", 0, 1400)}),
            ("elite", 1, [("baseline.read", None), ("briefing.daily", None), ("forecast.basic", None), ("companion.ask", 300), ("history.analysis", None), ("forecast.advanced", None), ("relationships.advanced", None), ("reports.custom", None), ("scenario.explore", None), ("medication.reminder", None), ("adherence.analytics", None)], {"IN": ("INR", 2, 99900), "US": ("USD", 2, 1499), "JP": ("JPY", 0, 2200)}),
        ]
        for plan_id, rev, fkeys, prices in tiers:
            pv = PlanVersion(plan_id=plan_id, revision=rev, status="ACTIVE", grants=grants(fkeys))
            self._plans[(plan_id, rev)] = pv
            for mkt, (cur, exp, amt) in prices.items():
                self._regional_prices[(mkt, plan_id, rev)] = RegionalOffer(
                    plan_id=plan_id,
                    revision=rev,
                    market_code=mkt,
                    currency=cur,
                    minor_unit_exponent=exp,
                    price_minor_units=amt,
                    storefront_product_id=f"syn.{plan_id}.{mkt.lower()}.monthly",
                )

    def create_or_publish_plan(
        self,
        *,
        plan_id: str,
        expected_latest_revision: int,
        feature_grants: list[FeatureGrant],
        status: str = "ACTIVE",
        market_code: str = "IN",
        currency: str = "INR",
        minor_unit_exponent: int = 2,
        price_minor_units: int = 0,
        storefront_product_id: str = "",
    ) -> PlanVersion:
        """Publish an arbitrary new plan or next immutable revision with CAS check (TMTS01 / TMTS02)."""
        existing_revs = [rev for (pid, rev) in self._plans if pid == plan_id]
        current_max = max(existing_revs, default=0)
        if expected_latest_revision != current_max:
            raise StaleRevisionConflict(
                f"Plan {plan_id} expected revision {expected_latest_revision}, current is {current_max}"
            )
        new_rev = current_max + 1
        for g in feature_grants:
            self._known_features.add(g.feature_key)
        pv = PlanVersion(plan_id=plan_id, revision=new_rev, status=status, grants=feature_grants)
        self._plans[(plan_id, new_rev)] = pv
        self._regional_prices[(market_code, plan_id, new_rev)] = RegionalOffer(
            plan_id=plan_id,
            revision=new_rev,
            market_code=market_code,
            currency=currency,
            minor_unit_exponent=minor_unit_exponent,
            price_minor_units=price_minor_units,
            storefront_product_id=storefront_product_id or f"syn.{plan_id}.{market_code.lower()}",
        )
        return pv

    def retire_plan(self, plan_id: str, revision: int) -> PlanVersion:
        """Retire a plan version from new purchases while preserving grandfathered subscribers (MTS-08)."""
        pv = self._plans[(plan_id, revision)]
        retired = pv.model_copy(update={"status": "RETIRED"})
        self._plans[(plan_id, revision)] = retired
        return retired

    def get_plan(self, plan_id: str, revision: int) -> PlanVersion | None:
        return self._plans.get((plan_id, revision))

    def get_active_plan(self, plan_id: str) -> PlanVersion | None:
        active = [
            pv for (pid, _rev), pv in self._plans.items()
            if pid == plan_id and pv.status == "ACTIVE"
        ]
        if not active:
            return None
        return max(active, key=lambda p: p.revision)

    def get_known_features(self) -> set[str]:
        return set(self._known_features)

    def resolve_storefront_product(
        self,
        *,
        market_code: str,
        storefront_product_id: str,
    ) -> RegionalOffer | None:
        for (mkt, _pid, _rev), offer in self._regional_prices.items():
            if mkt == market_code and offer.storefront_product_id == storefront_product_id:
                pv = self._plans.get((offer.plan_id, offer.revision))
                if pv is not None and pv.status == "ACTIVE":
                    return offer
        return None

    def list_catalog(self, market_code: str) -> dict[str, object]:
        plans_out: list[dict[str, object]] = []
        for (mkt, pid, rev), offer in sorted(self._regional_prices.items()):
            if mkt != market_code:
                continue
            pv = self._plans.get((pid, rev))
            if pv is None or pv.status != "ACTIVE":
                continue
            plans_out.append(
                {
                    "plan_id": pid,
                    "revision": rev,
                    "status": pv.status,
                    "currency": offer.currency,
                    "minor_unit_exponent": offer.minor_unit_exponent,
                    "price_minor_units": offer.price_minor_units,
                    "storefront_product_id": offer.storefront_product_id,
                    "grants": [g.model_dump(mode="json") for g in pv.grants],
                }
            )
        return {"market_code": market_code, "revision": 1, "plans": plans_out}
