-- Authoritative Core & Commercial v1.5 PostgreSQL Schema (Blueprint v1.6 Ch. 13, 27, 37)
-- NOTE: Non-owner runtime role `app_runtime` MUST have NOBYPASSRLS.
-- All health-bearing tables enforce composite subject/tenant keys and ENABLE + FORCE ROW LEVEL SECURITY.

BEGIN;

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_runtime') THEN
        CREATE ROLE app_runtime NOINHERIT LOGIN PASSWORD 'synthetic_dev_only_change_me';
    END IF;
    ALTER ROLE app_runtime NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
END $$;

-- ============================================================================
-- CORE SUBJECT, CONSENT, OBSERVATION, PHIM & RELEASE TABLES (public schema)
-- ============================================================================

CREATE TABLE IF NOT EXISTS subject (
    id uuid PRIMARY KEY,
    tenant_id uuid NOT NULL,
    age_eligible boolean NOT NULL DEFAULT false,
    locale text NOT NULL,
    timezone text NOT NULL,
    status text NOT NULL CHECK (status IN ('ACTIVE', 'SUSPENDED', 'DELETED')),
    consent_epoch bigint NOT NULL DEFAULT 0 CHECK (consent_epoch >= 0),
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, id)
);

CREATE TABLE IF NOT EXISTS consent_event (
    id uuid PRIMARY KEY,
    tenant_id uuid NOT NULL,
    subject_id uuid NOT NULL,
    purpose text NOT NULL,
    scopes jsonb NOT NULL,
    policy_version text NOT NULL,
    granted boolean NOT NULL,
    epoch bigint NOT NULL CHECK (epoch >= 0),
    occurred_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (tenant_id, subject_id) REFERENCES subject(tenant_id, id)
);

CREATE TABLE IF NOT EXISTS connection (
    id uuid PRIMARY KEY,
    tenant_id uuid NOT NULL,
    subject_id uuid NOT NULL,
    provider text NOT NULL,
    status text NOT NULL CHECK (status IN ('PENDING', 'ACTIVE', 'DISCONNECTED', 'REVOKED')),
    source_epoch bigint NOT NULL DEFAULT 1 CHECK (source_epoch >= 1),
    token_ref text,
    cursor text,
    last_sync timestamptz,
    UNIQUE (subject_id, id),
    FOREIGN KEY (tenant_id, subject_id) REFERENCES subject(tenant_id, id)
);

CREATE TABLE IF NOT EXISTS observation (
    id uuid PRIMARY KEY,
    tenant_id uuid NOT NULL,
    subject_id uuid NOT NULL,
    connection_id uuid NOT NULL,
    external_id text NOT NULL,
    revision integer NOT NULL CHECK (revision >= 0),
    metric_code text NOT NULL,
    value_num double precision,
    value_cat text,
    unit text NOT NULL,
    method text NOT NULL,
    origin_kind text NOT NULL CHECK (origin_kind IN ('measured', 'vendor_estimate', 'self_report', 'clinical', 'derived')),
    device_model text,
    firmware text,
    start_at timestamptz NOT NULL,
    end_at timestamptz NOT NULL,
    timezone_iana text NOT NULL,
    local_day date NOT NULL,
    observed_at timestamptz NOT NULL,
    received_at timestamptz NOT NULL,
    available_at timestamptz NOT NULL,
    quality_state text NOT NULL CHECK (quality_state IN ('VALID', 'QUARANTINED', 'SYNTHETIC', 'RETRACTED')),
    consent_version bigint NOT NULL CHECK (consent_version >= 0),
    payload_hash text NOT NULL,
    supersedes_id uuid,
    CHECK (end_at >= start_at),
    CHECK ((value_num IS NULL) <> (value_cat IS NULL)),
    UNIQUE (subject_id, connection_id, external_id, revision),
    UNIQUE (subject_id, id),
    FOREIGN KEY (subject_id, connection_id) REFERENCES connection(subject_id, id)
);

CREATE INDEX IF NOT EXISTS obs_subject_metric_time
    ON observation (subject_id, metric_code, end_at DESC);

CREATE TABLE IF NOT EXISTS daily_feature (
    id uuid PRIMARY KEY,
    tenant_id uuid NOT NULL,
    subject_id uuid NOT NULL,
    metric_code text NOT NULL,
    source_epoch bigint NOT NULL,
    local_day date NOT NULL,
    as_of timestamptz NOT NULL,
    value double precision,
    coverage double precision NOT NULL CHECK (coverage >= 0.0 AND coverage <= 1.0),
    version text NOT NULL,
    evidence_ids jsonb NOT NULL,
    UNIQUE (subject_id, id),
    FOREIGN KEY (tenant_id, subject_id) REFERENCES subject(tenant_id, id)
);

CREATE TABLE IF NOT EXISTS baseline (
    id uuid PRIMARY KEY,
    tenant_id uuid NOT NULL,
    subject_id uuid NOT NULL,
    metric_code text NOT NULL,
    source_epoch bigint NOT NULL,
    as_of timestamptz NOT NULL,
    config_version text NOT NULL,
    center double precision,
    scale double precision,
    q10 double precision,
    q90 double precision,
    n integer NOT NULL CHECK (n >= 0),
    coverage double precision NOT NULL CHECK (coverage >= 0.0 AND coverage <= 1.0),
    status text NOT NULL CHECK (status IN ('LEARNING', 'ELIGIBLE', 'FROZEN', 'STALE', 'SOURCE_CHANGED', 'INSUFFICIENT_OR_STALE')),
    UNIQUE (subject_id, id),
    FOREIGN KEY (tenant_id, subject_id) REFERENCES subject(tenant_id, id)
);

CREATE TABLE IF NOT EXISTS compatibility_profile (
    profile_id uuid NOT NULL,
    revision integer NOT NULL CHECK (revision >= 1),
    predicate jsonb NOT NULL,
    capability text NOT NULL,
    evidence_digest text NOT NULL,
    policy_version text NOT NULL,
    status text NOT NULL CHECK (status IN ('draft', 'approved', 'revoked', 'expired')),
    expires_at timestamptz,
    PRIMARY KEY (profile_id, revision)
);

CREATE TABLE IF NOT EXISTS release_artifact (
    release_id uuid PRIMARY KEY,
    component text NOT NULL,
    artifact_digest text NOT NULL,
    manifest jsonb NOT NULL,
    signer text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (component, artifact_digest)
);

CREATE TABLE IF NOT EXISTS cohort_pointer (
    cohort_id uuid PRIMARY KEY,
    generation bigint NOT NULL CHECK (generation >= 0),
    profile_id uuid NOT NULL,
    profile_revision integer NOT NULL,
    release_id uuid NOT NULL REFERENCES release_artifact(release_id),
    state text NOT NULL CHECK (state IN ('active', 'restricted')),
    FOREIGN KEY (profile_id, profile_revision) REFERENCES compatibility_profile(profile_id, revision)
);

CREATE TABLE IF NOT EXISTS model_registry (
    id uuid PRIMARY KEY,
    digest text NOT NULL UNIQUE,
    version text NOT NULL,
    status text NOT NULL CHECK (status IN ('DRAFT', 'SHADOW', 'APPROVED', 'SUSPENDED', 'RETIRED')),
    metrics_ref text NOT NULL,
    approval_ref text
);

CREATE TABLE IF NOT EXISTS claim_registry (
    id text NOT NULL,
    version text NOT NULL,
    source_url text NOT NULL,
    approved_text text NOT NULL,
    evidence_grade text NOT NULL CHECK (evidence_grade IN ('E1', 'E2', 'E3', 'E4')),
    reviewer text NOT NULL,
    expiry timestamptz NOT NULL,
    status text NOT NULL CHECK (status IN ('DRAFT', 'APPROVED', 'EXPIRED', 'WITHDRAWN')),
    PRIMARY KEY (id, version)
);

CREATE TABLE IF NOT EXISTS privacy_job (
    id uuid PRIMARY KEY,
    tenant_id uuid NOT NULL,
    subject_id uuid NOT NULL,
    job_type text NOT NULL CHECK (job_type IN ('EXPORT', 'DELETE', 'REVOKE_PURGE')),
    scope text NOT NULL,
    epoch bigint NOT NULL,
    state text NOT NULL CHECK (state IN ('QUEUED', 'RUNNING', 'SUCCEEDED', 'FAILED')),
    due_at timestamptz NOT NULL,
    manifest_ref text,
    FOREIGN KEY (tenant_id, subject_id) REFERENCES subject(tenant_id, id)
);

CREATE TABLE IF NOT EXISTS audit_event (
    id uuid PRIMARY KEY,
    tenant_id uuid NOT NULL,
    actor_ref text NOT NULL,
    subject_ref uuid,
    action text NOT NULL,
    resource_type text NOT NULL,
    result text NOT NULL,
    occurred_at timestamptz NOT NULL DEFAULT now()
);

-- Enable & FORCE RLS on all subject/tenant-bearing tables in public schema
DO $$
DECLARE
    tbl text;
BEGIN
    FOREACH tbl IN ARRAY ARRAY[
        'subject', 'consent_event', 'connection', 'observation',
        'daily_feature', 'baseline', 'privacy_job', 'audit_event'
    ]
    LOOP
        EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', tbl);
        EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY', tbl);
        EXECUTE format(
            'DROP POLICY IF EXISTS tenant_subject_isolation ON %I; ' ||
            'CREATE POLICY tenant_subject_isolation ON %I ' ||
            'USING (tenant_id = nullif(current_setting(''app.tenant_id'', true), '''')::uuid) ' ||
            'WITH CHECK (tenant_id = nullif(current_setting(''app.tenant_id'', true), '''')::uuid)',
            tbl, tbl
        );
    END LOOP;
END $$;

-- ============================================================================
-- COMMERCIAL v1.5 SCHEMA (Blueprint Ch. 37, pp. 91-92)
-- ============================================================================

CREATE SCHEMA IF NOT EXISTS commercial_v15;

CREATE TABLE IF NOT EXISTS commercial_v15.account_ref (
    tenant_id uuid NOT NULL,
    account_id uuid NOT NULL,
    PRIMARY KEY (tenant_id, account_id)
);

CREATE TABLE IF NOT EXISTS commercial_v15.health_subject_ref (
    tenant_id uuid NOT NULL,
    subject_id uuid NOT NULL,
    PRIMARY KEY (tenant_id, subject_id)
);

CREATE TABLE IF NOT EXISTS commercial_v15.billing_customer (
    tenant_id uuid NOT NULL,
    customer_id uuid NOT NULL,
    account_id uuid NOT NULL,
    provider text NOT NULL,
    provider_ref_hash text NOT NULL,
    PRIMARY KEY (tenant_id, customer_id),
    UNIQUE (provider, provider_ref_hash),
    FOREIGN KEY (tenant_id, account_id) REFERENCES commercial_v15.account_ref(tenant_id, account_id)
);

CREATE TABLE IF NOT EXISTS commercial_v15.product_feature (
    feature_key text PRIMARY KEY,
    risk_class text NOT NULL,
    protected boolean NOT NULL DEFAULT false,
    minimum_build text,
    default_enabled boolean NOT NULL DEFAULT false
);

CREATE TABLE IF NOT EXISTS commercial_v15.subscription_plan (
    plan_id text PRIMARY KEY,
    display_name text NOT NULL
);

CREATE TABLE IF NOT EXISTS commercial_v15.plan_version (
    plan_id text NOT NULL REFERENCES commercial_v15.subscription_plan(plan_id),
    revision bigint NOT NULL CHECK (revision > 0),
    effective_at timestamptz NOT NULL,
    status text NOT NULL CHECK (status IN ('DRAFT', 'APPROVED', 'ACTIVE', 'RETIRED')),
    digest text NOT NULL,
    PRIMARY KEY (plan_id, revision)
);

CREATE TABLE IF NOT EXISTS commercial_v15.plan_feature_grant (
    plan_id text NOT NULL,
    revision bigint NOT NULL,
    feature_key text NOT NULL REFERENCES commercial_v15.product_feature(feature_key),
    quota bigint CHECK (quota >= 0),
    aggregation text NOT NULL DEFAULT 'MAX' CHECK (aggregation IN ('MAX', 'SUM_EXPLICIT')),
    PRIMARY KEY (plan_id, revision, feature_key),
    FOREIGN KEY (plan_id, revision) REFERENCES commercial_v15.plan_version(plan_id, revision)
);

CREATE TABLE IF NOT EXISTS commercial_v15.provider_billing_product (
    provider text NOT NULL,
    environment text NOT NULL,
    app_id text NOT NULL,
    storefront text NOT NULL,
    product_id text NOT NULL,
    base_plan text NOT NULL DEFAULT '',
    plan_id text NOT NULL,
    revision bigint NOT NULL,
    period text NOT NULL,
    PRIMARY KEY (provider, environment, app_id, storefront, product_id, base_plan),
    FOREIGN KEY (plan_id, revision) REFERENCES commercial_v15.plan_version(plan_id, revision)
);

CREATE TABLE IF NOT EXISTS commercial_v15.subscription_contract (
    tenant_id uuid NOT NULL,
    contract_id uuid NOT NULL,
    account_id uuid NOT NULL,
    customer_id uuid NOT NULL,
    provider text NOT NULL,
    environment text NOT NULL,
    lineage_hash text NOT NULL,
    plan_id text NOT NULL,
    revision bigint NOT NULL,
    state text NOT NULL CHECK (state IN (
        'PENDING', 'ACTIVE', 'TRIAL_ACTIVE', 'GRACE_PERIOD',
        'CANCELED_ACTIVE', 'EXPIRED', 'SUSPENDED', 'REVOKED'
    )),
    paid_through timestamptz,
    source_revision bigint NOT NULL,
    PRIMARY KEY (tenant_id, contract_id),
    UNIQUE (provider, environment, lineage_hash),
    FOREIGN KEY (tenant_id, account_id) REFERENCES commercial_v15.account_ref(tenant_id, account_id),
    FOREIGN KEY (tenant_id, customer_id) REFERENCES commercial_v15.billing_customer(tenant_id, customer_id),
    FOREIGN KEY (plan_id, revision) REFERENCES commercial_v15.plan_version(plan_id, revision)
);

CREATE TABLE IF NOT EXISTS commercial_v15.subscription_transition (
    tenant_id uuid NOT NULL,
    transition_id uuid NOT NULL,
    contract_id uuid NOT NULL,
    next_plan text NOT NULL,
    next_revision bigint NOT NULL,
    effective_at timestamptz NOT NULL,
    state text NOT NULL CHECK (state IN ('PENDING', 'APPLIED', 'CANCELED')),
    source_revision bigint NOT NULL,
    PRIMARY KEY (tenant_id, transition_id),
    FOREIGN KEY (tenant_id, contract_id) REFERENCES commercial_v15.subscription_contract(tenant_id, contract_id),
    FOREIGN KEY (next_plan, next_revision) REFERENCES commercial_v15.plan_version(plan_id, revision)
);

CREATE TABLE IF NOT EXISTS commercial_v15.commercial_offer (
    offer_id text PRIMARY KEY,
    plan_id text NOT NULL,
    revision bigint NOT NULL,
    eligibility jsonb NOT NULL,
    valid_from timestamptz NOT NULL,
    valid_to timestamptz NOT NULL CHECK (valid_to > valid_from),
    nonstackable_group text,
    FOREIGN KEY (plan_id, revision) REFERENCES commercial_v15.plan_version(plan_id, revision)
);

CREATE TABLE IF NOT EXISTS commercial_v15.membership_seat (
    tenant_id uuid NOT NULL,
    seat_id uuid NOT NULL,
    contract_id uuid NOT NULL,
    subject_id uuid NOT NULL,
    accepted_at timestamptz,
    revoked_at timestamptz,
    PRIMARY KEY (tenant_id, seat_id),
    FOREIGN KEY (tenant_id, contract_id) REFERENCES commercial_v15.subscription_contract(tenant_id, contract_id),
    FOREIGN KEY (tenant_id, subject_id) REFERENCES commercial_v15.health_subject_ref(tenant_id, subject_id)
);

CREATE TABLE IF NOT EXISTS commercial_v15.entitlement_grant (
    tenant_id uuid NOT NULL,
    grant_id uuid NOT NULL,
    contract_id uuid NOT NULL,
    subject_id uuid NOT NULL,
    feature_key text NOT NULL REFERENCES commercial_v15.product_feature(feature_key),
    valid_from timestamptz NOT NULL,
    valid_to timestamptz NOT NULL CHECK (valid_to > valid_from),
    revoked_at timestamptz,
    revision bigint NOT NULL,
    PRIMARY KEY (tenant_id, grant_id),
    FOREIGN KEY (tenant_id, contract_id) REFERENCES commercial_v15.subscription_contract(tenant_id, contract_id),
    FOREIGN KEY (tenant_id, subject_id) REFERENCES commercial_v15.health_subject_ref(tenant_id, subject_id)
);

CREATE INDEX IF NOT EXISTS entitlement_lookup
    ON commercial_v15.entitlement_grant (tenant_id, subject_id, feature_key, valid_to);

CREATE TABLE IF NOT EXISTS commercial_v15.billing_event (
    provider text NOT NULL,
    environment text NOT NULL,
    event_id text NOT NULL,
    received_at timestamptz NOT NULL,
    proof_ref text NOT NULL,
    verification_state text NOT NULL,
    PRIMARY KEY (provider, environment, event_id)
);

CREATE TABLE IF NOT EXISTS commercial_v15.usage_counter (
    tenant_id uuid NOT NULL,
    subject_id uuid NOT NULL,
    feature_key text NOT NULL,
    window_start timestamptz NOT NULL,
    quota bigint NOT NULL CHECK (quota >= 0),
    reserved bigint NOT NULL CHECK (reserved >= 0),
    consumed bigint NOT NULL CHECK (consumed >= 0),
    CHECK (reserved + consumed <= quota),
    PRIMARY KEY (tenant_id, subject_id, feature_key, window_start),
    FOREIGN KEY (tenant_id, subject_id) REFERENCES commercial_v15.health_subject_ref(tenant_id, subject_id)
);

CREATE TABLE IF NOT EXISTS commercial_v15.usage_ledger (
    tenant_id uuid NOT NULL,
    request_id uuid NOT NULL,
    subject_id uuid NOT NULL,
    feature_key text NOT NULL,
    window_start timestamptz NOT NULL,
    units bigint NOT NULL CHECK (units > 0),
    state text NOT NULL CHECK (state IN ('RESERVED', 'SETTLED', 'RELEASED')),
    PRIMARY KEY (tenant_id, request_id),
    FOREIGN KEY (tenant_id, subject_id, feature_key, window_start)
        REFERENCES commercial_v15.usage_counter(tenant_id, subject_id, feature_key, window_start)
);

CREATE TABLE IF NOT EXISTS commercial_v15.policy_revision (
    revision bigint PRIMARY KEY,
    digest text NOT NULL UNIQUE,
    effective_at timestamptz NOT NULL,
    signed_ref text NOT NULL
);

CREATE TABLE IF NOT EXISTS commercial_v15.subject_fence (
    tenant_id uuid NOT NULL,
    subject_id uuid NOT NULL,
    consent_epoch bigint NOT NULL,
    entitlement_revision bigint NOT NULL,
    state_version bigint NOT NULL,
    PRIMARY KEY (tenant_id, subject_id),
    FOREIGN KEY (tenant_id, subject_id) REFERENCES commercial_v15.health_subject_ref(tenant_id, subject_id)
);

CREATE TABLE IF NOT EXISTS commercial_v15.phim_state (
    tenant_id uuid NOT NULL,
    subject_id uuid NOT NULL,
    state_version bigint NOT NULL,
    predecessor bigint,
    cutoff timestamptz NOT NULL,
    consent_epoch bigint NOT NULL,
    state_ref text NOT NULL,
    digest text NOT NULL,
    PRIMARY KEY (tenant_id, subject_id, state_version),
    FOREIGN KEY (tenant_id, subject_id) REFERENCES commercial_v15.health_subject_ref(tenant_id, subject_id)
);

CREATE TABLE IF NOT EXISTS commercial_v15.outbox (
    event_id uuid PRIMARY KEY,
    tenant_id uuid NOT NULL,
    event_type text NOT NULL,
    aggregate_revision bigint NOT NULL,
    payload_ref text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

DO $$
DECLARE
    t text;
BEGIN
    FOREACH t IN ARRAY ARRAY[
        'account_ref', 'health_subject_ref', 'billing_customer', 'subscription_contract',
        'subscription_transition', 'membership_seat', 'entitlement_grant',
        'usage_counter', 'usage_ledger', 'subject_fence', 'phim_state', 'outbox'
    ]
    LOOP
        EXECUTE format('ALTER TABLE commercial_v15.%I ENABLE ROW LEVEL SECURITY', t);
        EXECUTE format('ALTER TABLE commercial_v15.%I FORCE ROW LEVEL SECURITY', t);
        EXECUTE format(
            'DROP POLICY IF EXISTS tenant_rls ON commercial_v15.%I; ' ||
            'CREATE POLICY tenant_rls ON commercial_v15.%I ' ||
            'USING (tenant_id = nullif(current_setting(''app.tenant_id'', true), '''')::uuid) ' ||
            'WITH CHECK (tenant_id = nullif(current_setting(''app.tenant_id'', true), '''')::uuid)',
            t, t
        );
    END LOOP;
END $$;

COMMIT;
