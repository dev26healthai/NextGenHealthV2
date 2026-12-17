"""Security, Webhook Signature Verification, Circuit Breaker & Admin RBAC/MFA Controls (FSE-07/12, ARC-14)."""

from __future__ import annotations

import hashlib
import hmac
import time
from enum import StrEnum


class CircuitState(StrEnum):
    CLOSED = "CLOSED"
    OPEN = "OPEN"
    HALF_OPEN = "HALF_OPEN"


class CircuitBreaker:
    """Fault containment circuit breaker preventing cascading external provider outages (ARC-14)."""

    def __init__(self, *, failure_threshold: int = 2, cooldown_seconds: float = 30.0) -> None:
        self.failure_threshold = failure_threshold
        self.cooldown_seconds = cooldown_seconds
        self.state = CircuitState.CLOSED
        self.failure_count = 0
        self.opened_at: float | None = None

    def allow_request(self, *, now_monotonic: float | None = None) -> bool:
        now = time.monotonic() if now_monotonic is None else now_monotonic
        if self.state == CircuitState.CLOSED:
            return True
        if self.state == CircuitState.OPEN:
            assert self.opened_at is not None
            if (now - self.opened_at) >= self.cooldown_seconds:
                self.state = CircuitState.HALF_OPEN
                return True
            return False
        return True

    def record_success(self) -> None:
        self.failure_count = 0
        self.opened_at = None
        self.state = CircuitState.CLOSED

    def record_failure(self, *, now_monotonic: float | None = None) -> CircuitState:
        now = time.monotonic() if now_monotonic is None else now_monotonic
        self.failure_count += 1
        if self.failure_count >= self.failure_threshold or self.state == CircuitState.HALF_OPEN:
            self.state = CircuitState.OPEN
            self.opened_at = now
        return self.state


class WebhookSignatureVerifier:
    """HMAC-SHA256 provider webhook signature & replay verifier (FSE-07, Ch. 30/34)."""

    def __init__(self, secrets_by_provider: dict[str, str] | None = None) -> None:
        self._secrets = secrets_by_provider or {
            "apple": "synthetic-apple-webhook-secret-v1",
            "google": "synthetic-google-webhook-secret-v1",
        }
        self._seen_nonces: set[tuple[str, str]] = set()

    def sign(self, provider: str, payload_bytes: bytes) -> str:
        secret = self._secrets[provider].encode("utf-8")
        return hmac.new(secret, payload_bytes, hashlib.sha256).hexdigest()

    def verify(
        self,
        *,
        provider: str,
        payload_bytes: bytes,
        signature_hex: str | None,
        event_id: str,
    ) -> tuple[bool, str]:
        if provider not in self._secrets or not signature_hex:
            return False, "MISSING_OR_UNKNOWN_PROVIDER_SIGNATURE"
        expected = self.sign(provider, payload_bytes)
        if not hmac.compare_digest(expected, signature_hex):
            return False, "INVALID_WEBHOOK_SIGNATURE"
        nonce_key = (provider, event_id)
        if nonce_key in self._seen_nonces:
            return True, "REPLAY_DUPLICATE"
        self._seen_nonces.add(nonce_key)
        return True, "VERIFIED"


def verify_admin_headers(
    *,
    admin_role: str | None,
    mfa_status: str | None,
    allowed_roles: set[str],
) -> tuple[bool, int, str]:
    """Enforce scoped RBAC + MFA for admin control-plane endpoints (FSE-02 / FSE-12)."""
    if not admin_role or mfa_status != "verified":
        return False, 401, "ADMIN_MFA_REQUIRED"
    if admin_role not in allowed_roles:
        return False, 403, "INSUFFICIENT_ADMIN_ROLE"
    return True, 200, "AUTHORIZED"
