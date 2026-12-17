"""Identity & Adult-Only Onboarding Service (Blueprint v1.6 PR-01, MTS-10, GHP-06)."""

from __future__ import annotations

from dataclasses import dataclass, field


class UnderageOnboardingError(ValueError):
    """Raised when an underage (<18) onboarding attempt is rejected."""


@dataclass
class SubjectIdentityRecord:
    tenant_id: str
    account_id: str
    subject_id: str
    billing_customer_id: str | None
    age_eligible: bool


class IdentityService:
    """Enforces adult-only onboarding and strict payer vs. health-subject separation."""

    def __init__(self) -> None:
        self._subjects: dict[tuple[str, str], SubjectIdentityRecord] = {}
        self._account_to_own_subject: dict[tuple[str, str], str] = {}
        self._delegated_access: dict[tuple[str, str], set[str]] = {}

    def register_adult_account(
        self,
        *,
        tenant_id: str,
        account_id: str,
        subject_id: str,
        age_years: int,
        billing_customer_id: str | None = None,
    ) -> dict[str, object]:
        """Reject under-18 leaving zero stored health/subject records (T01 / PR-01)."""
        if age_years < 18:
            raise UnderageOnboardingError("Adult onboarding only (minimum age 18); no records persisted")
        rec = SubjectIdentityRecord(
            tenant_id=tenant_id,
            account_id=account_id,
            subject_id=subject_id,
            billing_customer_id=billing_customer_id,
            age_eligible=True,
        )
        self._subjects[(tenant_id, subject_id)] = rec
        self._account_to_own_subject[(tenant_id, account_id)] = subject_id
        self._delegated_access.setdefault((tenant_id, subject_id), set())
        return {
            "tenant_id": tenant_id,
            "account_id": account_id,
            "subject_id": subject_id,
            "billing_customer_id": billing_customer_id,
            "age_eligible": True,
        }

    def get_subject(self, tenant_id: str, subject_id: str) -> SubjectIdentityRecord | None:
        return self._subjects.get((tenant_id, subject_id))

    def can_access_subject_health(self, tenant_id: str, actor_account_id: str, subject_id: str) -> bool:
        """Payer/account cannot read another subject's health data unless explicitly delegated (MTS-10 / TMTS10)."""
        rec = self._subjects.get((tenant_id, subject_id))
        if rec is None or not rec.age_eligible:
            return False
        if rec.account_id == actor_account_id:
            return True
        return actor_account_id in self._delegated_access.get((tenant_id, subject_id), set())

    def grant_delegated_access(self, tenant_id: str, owner_subject_id: str, delegate_account_id: str) -> None:
        if (tenant_id, owner_subject_id) not in self._subjects:
            raise KeyError("Unknown subject")
        self._delegated_access.setdefault((tenant_id, owner_subject_id), set()).add(delegate_account_id)

    def revoke_delegated_access(self, tenant_id: str, owner_subject_id: str, delegate_account_id: str) -> None:
        self._delegated_access.get((tenant_id, owner_subject_id), set()).discard(delegate_account_id)
