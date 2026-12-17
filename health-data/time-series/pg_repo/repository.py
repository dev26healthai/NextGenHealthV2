"""psycopg3 Parameterized PostgreSQL Repository with Transaction-Local RLS Fencing (PR-11, ARC-05)."""

from __future__ import annotations

from contextlib import contextmanager
from typing import Any, Iterator

import psycopg


class PostgresRlsRepository:
    """Executes parameterized SQL inside transaction-local `app.tenant_id` / `app.subject_id` RLS contexts."""

    def __init__(self, dsn: str, *, connection_factory: Any | None = None) -> None:
        self._dsn = dsn
        self._connect = connection_factory or psycopg.connect

    @contextmanager
    def tenant_transaction(self, *, tenant_id: str, subject_id: str | None = None) -> Iterator[Any]:
        """Open a transaction and set local Postgres RLS settings (`set_config(..., true)`)."""
        with self._connect(self._dsn) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT set_config('app.tenant_id', %s, true)", (tenant_id,))
                if subject_id is not None:
                    cur.execute("SELECT set_config('app.subject_id', %s, true)", (subject_id,))
                yield cur

    def upsert_subject(
        self,
        *,
        tenant_id: str,
        subject_id: str,
        locale: str,
        timezone_iana: str,
        consent_epoch: int,
    ) -> None:
        with self.tenant_transaction(tenant_id=tenant_id, subject_id=subject_id) as cur:
            cur.execute(
                """
                INSERT INTO subject (id, tenant_id, age_eligible, locale, timezone, status, consent_epoch)
                VALUES (%s, %s, true, %s, %s, 'ACTIVE', %s)
                ON CONFLICT (id) DO UPDATE
                SET locale = EXCLUDED.locale, timezone = EXCLUDED.timezone, consent_epoch = EXCLUDED.consent_epoch
                """,
                (subject_id, tenant_id, locale, timezone_iana, consent_epoch),
            )

    def insert_consent_event(
        self,
        *,
        event_id: str,
        tenant_id: str,
        subject_id: str,
        purpose: str,
        scopes_json: str,
        policy_version: str,
        granted: bool,
        epoch: int,
    ) -> None:
        with self.tenant_transaction(tenant_id=tenant_id, subject_id=subject_id) as cur:
            cur.execute(
                """
                INSERT INTO consent_event (id, tenant_id, subject_id, purpose, scopes, policy_version, granted, epoch)
                VALUES (%s, %s, %s, %s, %s::jsonb, %s, %s, %s)
                """,
                (event_id, tenant_id, subject_id, purpose, scopes_json, policy_version, granted, epoch),
            )

    def fetch_observations(
        self,
        *,
        tenant_id: str,
        subject_id: str,
        metric_code: str,
        limit: int = 100,
    ) -> list[Any]:
        with self.tenant_transaction(tenant_id=tenant_id, subject_id=subject_id) as cur:
            cur.execute(
                """
                SELECT id, metric_code, value_num, unit, method, end_at, quality_state
                FROM observation
                WHERE tenant_id = %s AND subject_id = %s AND metric_code = %s
                ORDER BY end_at DESC
                LIMIT %s
                """,
                (tenant_id, subject_id, metric_code, limit),
            )
            return list(cur.fetchall())
