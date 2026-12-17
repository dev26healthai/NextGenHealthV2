"""Synthetic Subscription Lifecycle, Provider Verification & Multi-Currency Ledger (MTS-04..09/15, GCO-02)."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from entitlement_contracts.models import FeatureGrant
from plan_service.catalog import CommercialCatalogService


@dataclass
class SubscriptionContract:
    contract_id: str
    tenant_id: str
    account_id: str
    subject_id: str
    provider: str
    environment: str
    lineage_hash: str
    plan_id: str
    revision: int
    state: str  # ACTIVE | CANCELED_ACTIVE | EXPIRED | REVOKED | GRACE_PERIOD
    paid_through: datetime
    pending_transition: dict[str, object] | None = None


class BillingLifecycleService:
    """Manages synthetic Apple/Google purchase binding, transitions, cross-provider overlap, and integer currency ledger."""

    def __init__(self, catalog: CommercialCatalogService) -> None:
        self._catalog = catalog
        self._contracts_by_lineage: dict[tuple[str, str, str], SubscriptionContract] = {}
        self._contracts_by_account: dict[tuple[str, str], list[SubscriptionContract]] = {}
        self._processed_events: set[tuple[str, str, str]] = set()
        self._ledger_entries: list[dict[str, object]] = []
        self._discrepancies: list[dict[str, object]] = []

    def verify_purchase(
        self,
        *,
        tenant_id: str,
        account_id: str,
        subject_id: str,
        provider: str,
        environment: str,
        market_code: str,
        storefront_product_id: str,
        transaction_token: str,
        now: datetime | None = None,
    ) -> dict[str, object]:
        """Verify synthetic provider purchase, bind uniquely to account, and reject unmapped products."""
        if environment not in {"sandbox", "synthetic"}:
            raise PermissionError("Live billing environments prohibited in synthetic mode")
        offer = self._catalog.resolve_storefront_product(
            market_code=market_code, storefront_product_id=storefront_product_id
        )
        if offer is None:
            raise ValueError(f"Unmapped or retired storefront product: {storefront_product_id}")

        ts = now or datetime.now(timezone.utc)
        lineage_hash = hashlib.sha256(f"{provider}:{environment}:{transaction_token}".encode("utf-8")).hexdigest()
        existing = self._contracts_by_lineage.get((provider, environment, lineage_hash))
        if existing is not None:
            if existing.account_id != account_id or existing.tenant_id != tenant_id:
                raise PermissionError("Cross-account purchase claim rejected (TFSE05 / TMTS09)")
            return self._serialize_contract(existing)

        # Detect active contract on another provider (warn user without silently canceling, MTS-09)
        prior_contracts = self._contracts_by_account.get((tenant_id, account_id), [])
        overlap_warning = any(
            c.provider != provider and c.state in {"ACTIVE", "CANCELED_ACTIVE", "GRACE_PERIOD"}
            for c in prior_contracts
        )

        contract = SubscriptionContract(
            contract_id=str(uuid4()),
            tenant_id=tenant_id,
            account_id=account_id,
            subject_id=subject_id,
            provider=provider,
            environment=environment,
            lineage_hash=lineage_hash,
            plan_id=offer.plan_id,
            revision=offer.revision,
            state="ACTIVE",
            paid_through=ts + timedelta(days=30),
        )
        self._contracts_by_lineage[(provider, environment, lineage_hash)] = contract
        prior_contracts.append(contract)
        self._contracts_by_account[(tenant_id, account_id)] = prior_contracts

        # Integer minor-unit ledger entry (GCO-02 — zero float math)
        self._ledger_entries.append(
            {
                "entry_id": str(uuid4()),
                "tenant_id": tenant_id,
                "contract_id": contract.contract_id,
                "provider": provider,
                "currency": offer.currency,
                "minor_unit_exponent": offer.minor_unit_exponent,
                "gross_minor_units": offer.price_minor_units,
                "event_type": "PURCHASE",
                "occurred_at": ts.isoformat(),
            }
        )
        out = self._serialize_contract(contract)
        out["cross_provider_overlap_warning"] = overlap_warning
        return out

    def process_provider_event(
        self,
        *,
        provider: str,
        environment: str,
        event_id: str,
        lineage_hash: str,
        event_type: str,
        effective_at: datetime,
        next_plan_id: str | None = None,
    ) -> dict[str, object]:
        """Idempotently handle RENEW, DOWNGRADE_SCHEDULED, CANCEL_DOWNGRADE, UPGRADE, REFUND, REVOKE."""
        dedup = (provider, environment, event_id)
        if dedup in self._processed_events:
            return {"status": "DUPLICATE_IGNORED", "event_id": event_id}
        self._processed_events.add(dedup)

        contract = self._contracts_by_lineage.get((provider, environment, lineage_hash))
        if contract is None:
            self._discrepancies.append({"event_id": event_id, "reason": "UNKNOWN_CONTRACT"})
            return {"status": "DISCREPANCY_RECORDED", "event_id": event_id}

        if event_type == "DOWNGRADE_SCHEDULED" and next_plan_id:
            pv = self._catalog.get_active_plan(next_plan_id)
            if pv is None:
                raise ValueError(f"Unknown target plan {next_plan_id}")
            contract.pending_transition = {
                "next_plan_id": pv.plan_id,
                "next_revision": pv.revision,
                "effective_at": contract.paid_through.isoformat(),
                "state": "PENDING",
            }
        elif event_type == "CANCEL_DOWNGRADE":
            contract.pending_transition = None
        elif event_type == "UPGRADE" and next_plan_id:
            pv = self._catalog.get_active_plan(next_plan_id)
            if pv is None:
                raise ValueError(f"Unknown target plan {next_plan_id}")
            contract.plan_id = pv.plan_id
            contract.revision = pv.revision
            contract.pending_transition = None
            contract.state = "ACTIVE"
        elif event_type in {"REFUND", "REVOKE"}:
            contract.state = "REVOKED"
            contract.pending_transition = None
        elif event_type == "RENEW":
            if contract.pending_transition is not None:
                contract.plan_id = str(contract.pending_transition["next_plan_id"])
                contract.revision = int(contract.pending_transition["next_revision"])  # type: ignore[arg-type]
                contract.pending_transition = None
            contract.paid_through = effective_at + timedelta(days=30)
            contract.state = "ACTIVE"

        return {"status": "PROCESSED", "contract": self._serialize_contract(contract)}

    def restore_purchases(
        self,
        *,
        tenant_id: str,
        account_id: str,
        provider: str,
        environment: str,
        transaction_token: str,
    ) -> dict[str, object]:
        lineage_hash = hashlib.sha256(f"{provider}:{environment}:{transaction_token}".encode("utf-8")).hexdigest()
        contract = self._contracts_by_lineage.get((provider, environment, lineage_hash))
        if contract is None:
            return {"restored": False, "reason_code": "NO_PURCHASE_FOUND"}
        if contract.tenant_id != tenant_id or contract.account_id != account_id:
            raise PermissionError("Purchase belongs to a different account; conflict routed to support")
        return {"restored": True, "contract": self._serialize_contract(contract)}

    def get_subscription(self, tenant_id: str, account_id: str) -> dict[str, object]:
        contracts = self._contracts_by_account.get((tenant_id, account_id), [])
        active = [c for c in contracts if c.state in {"ACTIVE", "CANCELED_ACTIVE", "GRACE_PERIOD"}]
        if not active:
            return {"contract_id": "free-baseline", "plan_id": "free", "revision": 1, "status": "FREE_BASELINE"}
        return self._serialize_contract(active[-1])

    def get_active_grants(
        self,
        tenant_id: str,
        subject_id: str,
        at_time: datetime,
    ) -> list[FeatureGrant]:
        """Resolve FeatureGrants from verified active contracts or free baseline (never ordinal tier rank)."""
        contracts = [
            c
            for (t_id, _acc), cs in self._contracts_by_account.items()
            if t_id == tenant_id
            for c in cs
            if c.subject_id == subject_id and c.state in {"ACTIVE", "CANCELED_ACTIVE", "GRACE_PERIOD"} and c.paid_through > at_time
        ]
        if contracts:
            grants: list[FeatureGrant] = []
            for c in contracts:
                pv = self._catalog.get_plan(c.plan_id, c.revision)
                if pv is not None:
                    grants.extend(pv.grants)
            return grants

        free_pv = self._catalog.get_active_plan("free")
        return list(free_pv.grants) if free_pv else []

    def reconcile_settlement_totals(
        self, *, tenant_id: str, currency: str, expected_total_minor_units: int
    ) -> dict[str, object]:
        actual = sum(
            int(e["gross_minor_units"])  # type: ignore[arg-type]
            for e in self._ledger_entries
            if e["tenant_id"] == tenant_id and e["currency"] == currency
        )
        matched = actual == expected_total_minor_units
        if not matched:
            self._discrepancies.append(
                {
                    "tenant_id": tenant_id,
                    "currency": currency,
                    "actual": actual,
                    "expected": expected_total_minor_units,
                }
            )
        return {
            "matched": matched,
            "actual_minor_units": actual,
            "expected_minor_units": expected_total_minor_units,
            "discrepancies": len(self._discrepancies),
        }

    @staticmethod
    def _serialize_contract(c: SubscriptionContract) -> dict[str, object]:
        return {
            "contract_id": c.contract_id,
            "plan_id": c.plan_id,
            "revision": c.revision,
            "provider": c.provider,
            "status": c.state,
            "paid_through": c.paid_through.isoformat(),
            "lineage_hash": c.lineage_hash,
            "pending_transition": c.pending_transition,
        }
