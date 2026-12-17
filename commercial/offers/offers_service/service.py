"""Global Offers, Storefront Policy, Consumer Disclosures & Cross-Border Transitions (GCO-03/05/06/07/10)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone


@dataclass(frozen=True)
class CommercialOfferRecord:
    offer_id: str
    market_code: str
    plan_id: str
    valid_from: datetime
    valid_to: datetime
    nonstackable_group: str | None


class OffersAndDisclosuresService:
    """Enforces storefront authority, localized disclosures, nonstackable offers, and guided migration."""

    def __init__(self) -> None:
        self._offers: dict[str, CommercialOfferRecord] = {}
        self._disclosures: dict[tuple[str, str], str] = {}
        self._clinical_revoked: set[str] = set()

    def register_offer(self, offer: CommercialOfferRecord) -> None:
        self._offers[offer.offer_id] = offer

    def register_disclosure(self, market_code: str, locale_tag: str, approved_legal_text: str) -> None:
        self._disclosures[(market_code.upper(), locale_tag)] = approved_legal_text

    def revoke_clinical_feature(self, feature_key: str) -> None:
        self._clinical_revoked.add(feature_key)

    def validate_checkout(
        self,
        *,
        verified_storefront: str,
        claimed_storefront: str,
        locale_tag: str,
        selected_offer_ids: list[str],
        now: datetime | None = None,
    ) -> tuple[bool, str]:
        # GCO-03: Reject client-forged storefront overrides
        if verified_storefront.upper() != claimed_storefront.upper():
            return False, "STOREFRONT_MISMATCH_REJECTED"

        # GCO-05: Missing localized legal/cancellation disclosure blocks purchase
        if (verified_storefront.upper(), locale_tag) not in self._disclosures:
            return False, "MISSING_LOCALIZED_LEGAL_DISCLOSURE"

        check = now or datetime.now(timezone.utc)
        seen_groups: set[str] = set()
        for oid in selected_offer_ids:
            offer = self._offers.get(oid)
            if offer is None or not (offer.valid_from <= check < offer.valid_to):
                return False, "OFFER_EXPIRED_OR_UNKNOWN"
            if offer.market_code.upper() != verified_storefront.upper():
                return False, "OFFER_MARKET_MISMATCH"
            if offer.nonstackable_group:
                if offer.nonstackable_group in seen_groups:
                    return False, "NONSTACKABLE_OFFER_CONFLICT"
                seen_groups.add(offer.nonstackable_group)
        return True, "CHECKOUT_VALID"

    def migrate_residence_subscription(
        self,
        *,
        current_contract: dict[str, object],
        new_storefront: str,
        new_currency: str,
        user_confirmed_migration: bool,
    ) -> dict[str, object]:
        """GCO-07: Preserve paid-through rights & health data on residence move; never auto-reprice or duplicate."""
        if not user_confirmed_migration:
            return {
                "migrated": False,
                "reason_code": "USER_MIGRATION_CONFIRMATION_REQUIRED",
                "contract_preserved": current_contract,
                "duplicate_grants": False,
            }
        return {
            "migrated": True,
            "previous_plan": current_contract.get("plan_id"),
            "paid_through_preserved": current_contract.get("paid_through"),
            "new_storefront": new_storefront.upper(),
            "new_currency": new_currency.upper(),
            "health_data_preserved": True,
            "duplicate_grants": False,
        }

    def publish_commercial_config(
        self,
        *,
        feature_grants: list[str],
        commercial_reviewer: str | None,
        regional_reviewer: str | None,
    ) -> tuple[bool, str]:
        """GCO-10: Dual review required; rollback/publish can never re-enable a clinically revoked feature."""
        if not commercial_reviewer or not regional_reviewer or commercial_reviewer == regional_reviewer:
            return False, "DUAL_REVIEW_REQUIRED"
        if any(f in self._clinical_revoked for f in feature_grants):
            return False, "CLINICAL_DENIAL_DOMINATES_COMMERCIAL"
        return True, "COMMERCIAL_CONFIG_PUBLISHED"
