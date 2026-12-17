-- Authoritative Global v1.6 Additive Schema (Blueprint v1.6 Ch. 53, p. 118)
-- Covers all 25 global schema entities with explicit data-home/subject scope and RLS.

BEGIN;

CREATE SCHEMA IF NOT EXISTS global_v16;

CREATE TABLE IF NOT EXISTS global_v16.locale_registry (
    locale_tag text PRIMARY KEY,
    script text NOT NULL,
    direction text NOT NULL CHECK (direction IN ('ltr', 'rtl')),
    status text NOT NULL CHECK (status IN ('DRAFT', 'ACTIVE', 'DEPRECATED'))
);

CREATE TABLE IF NOT EXISTS global_v16.translation_key (
    key_id text PRIMARY KEY,
    risk_class text NOT NULL CHECK (risk_class IN ('ui', 'clinical', 'legal', 'safety')),
    description text NOT NULL,
    placeholders jsonb NOT NULL DEFAULT '[]'::jsonb
);

CREATE TABLE IF NOT EXISTS global_v16.translation_revision (
    key_id text NOT NULL REFERENCES global_v16.translation_key(key_id),
    locale_tag text NOT NULL REFERENCES global_v16.locale_registry(locale_tag),
    revision bigint NOT NULL CHECK (revision > 0),
    icu_message text NOT NULL,
    status text NOT NULL CHECK (status IN ('DRAFT', 'REVIEWED', 'APPROVED', 'REVOKED')),
    PRIMARY KEY (key_id, locale_tag, revision)
);

CREATE TABLE IF NOT EXISTS global_v16.market_registry (
    market_code text PRIMARY KEY,
    status text NOT NULL CHECK (status IN ('DRAFT', 'APPROVED', 'APPROVED_SCOPE', 'STAGED', 'ACTIVE', 'SUSPENDED', 'RETIRED')),
    default_cell text NOT NULL,
    clinical_enabled boolean NOT NULL DEFAULT false,
    commercial_enabled boolean NOT NULL DEFAULT false
);

CREATE TABLE IF NOT EXISTS global_v16.market_policy_revision (
    market_code text NOT NULL REFERENCES global_v16.market_registry(market_code),
    revision bigint NOT NULL CHECK (revision > 0),
    effective_at timestamptz NOT NULL,
    policy_digest text NOT NULL,
    signed_ref text NOT NULL,
    PRIMARY KEY (market_code, revision)
);

CREATE TABLE IF NOT EXISTS global_v16.language_pack (
    pack_id uuid PRIMARY KEY,
    locale_tag text NOT NULL REFERENCES global_v16.locale_registry(locale_tag),
    pack_version text NOT NULL,
    content_sha256 text NOT NULL,
    signature_ref text NOT NULL,
    status text NOT NULL CHECK (status IN ('SYNTHETIC_DRAFT', 'APPROVED', 'REVOKED')),
    UNIQUE (locale_tag, pack_version)
);

CREATE TABLE IF NOT EXISTS global_v16.linguistic_approval (
    approval_id uuid PRIMARY KEY,
    pack_id uuid NOT NULL REFERENCES global_v16.language_pack(pack_id),
    reviewer_id text NOT NULL,
    reviewer_role text NOT NULL CHECK (reviewer_role IN ('linguist', 'clinical_linguist', 'legal_reviewer')),
    approved_at timestamptz NOT NULL,
    expires_at timestamptz NOT NULL
);

CREATE TABLE IF NOT EXISTS global_v16.jurisdiction_requirement (
    requirement_id uuid PRIMARY KEY,
    market_code text NOT NULL REFERENCES global_v16.market_registry(market_code),
    framework text NOT NULL,
    intended_use text NOT NULL,
    status text NOT NULL CHECK (status IN ('PENDING_COUNSEL', 'APPROVED', 'EXPIRED', 'BLOCKED')),
    effective_at timestamptz
);

CREATE TABLE IF NOT EXISTS global_v16.regional_feature_grant (
    market_code text NOT NULL REFERENCES global_v16.market_registry(market_code),
    locale_tag text NOT NULL REFERENCES global_v16.locale_registry(locale_tag),
    feature_key text NOT NULL,
    allowed boolean NOT NULL DEFAULT false,
    policy_revision bigint NOT NULL,
    PRIMARY KEY (market_code, locale_tag, feature_key)
);

CREATE TABLE IF NOT EXISTS global_v16.clinical_knowledge_revision (
    knowledge_id text NOT NULL,
    market_code text NOT NULL REFERENCES global_v16.market_registry(market_code),
    revision bigint NOT NULL CHECK (revision > 0),
    source_authority text NOT NULL,
    clinical_reviewer text NOT NULL,
    expires_at timestamptz NOT NULL,
    digest text NOT NULL,
    PRIMARY KEY (knowledge_id, market_code, revision)
);

CREATE TABLE IF NOT EXISTS global_v16.model_population_approval (
    approval_id uuid PRIMARY KEY,
    model_digest text NOT NULL,
    market_code text NOT NULL REFERENCES global_v16.market_registry(market_code),
    population_scope text NOT NULL,
    reviewer text NOT NULL,
    expires_at timestamptz NOT NULL,
    status text NOT NULL CHECK (status IN ('APPROVED', 'SUSPENDED', 'REVOKED'))
);

CREATE TABLE IF NOT EXISTS global_v16.model_language_approval (
    approval_id uuid PRIMARY KEY,
    model_digest text NOT NULL,
    locale_tag text NOT NULL REFERENCES global_v16.locale_registry(locale_tag),
    task_type text NOT NULL,
    reviewer text NOT NULL,
    expires_at timestamptz NOT NULL,
    status text NOT NULL CHECK (status IN ('APPROVED', 'SUSPENDED', 'REVOKED'))
);

CREATE TABLE IF NOT EXISTS global_v16.subject_ref (
    tenant_id uuid NOT NULL,
    subject_id uuid NOT NULL,
    PRIMARY KEY (tenant_id, subject_id)
);

CREATE TABLE IF NOT EXISTS global_v16.data_home_assignment (
    tenant_id uuid NOT NULL,
    subject_id uuid NOT NULL,
    revision bigint NOT NULL CHECK (revision > 0),
    cell_id text NOT NULL,
    legal_basis text NOT NULL,
    assigned_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, subject_id, revision),
    FOREIGN KEY (tenant_id, subject_id) REFERENCES global_v16.subject_ref(tenant_id, subject_id)
);

CREATE TABLE IF NOT EXISTS global_v16.subject_global_context (
    tenant_id uuid NOT NULL,
    subject_id uuid NOT NULL,
    context_revision bigint NOT NULL CHECK (context_revision >= 0),
    ui_locale text NOT NULL,
    conversation_locale text NOT NULL,
    residence_country text NOT NULL,
    current_country text NOT NULL,
    storefront_country text NOT NULL,
    currency text NOT NULL,
    jurisdiction text NOT NULL,
    data_home_cell text NOT NULL,
    iana_timezone text NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, subject_id, context_revision),
    FOREIGN KEY (tenant_id, subject_id) REFERENCES global_v16.subject_ref(tenant_id, subject_id)
);

CREATE TABLE IF NOT EXISTS global_v16.travel_context_event (
    event_id uuid PRIMARY KEY,
    tenant_id uuid NOT NULL,
    subject_id uuid NOT NULL,
    from_timezone text NOT NULL,
    to_timezone text NOT NULL,
    current_country text NOT NULL,
    started_at timestamptz NOT NULL,
    ended_at timestamptz,
    FOREIGN KEY (tenant_id, subject_id) REFERENCES global_v16.subject_ref(tenant_id, subject_id)
);

CREATE TABLE IF NOT EXISTS global_v16.data_transfer_approval (
    transfer_id uuid PRIMARY KEY,
    tenant_id uuid NOT NULL,
    subject_id uuid NOT NULL,
    from_cell text NOT NULL,
    to_cell text NOT NULL,
    legal_reviewer text NOT NULL,
    approved_at timestamptz NOT NULL,
    FOREIGN KEY (tenant_id, subject_id) REFERENCES global_v16.subject_ref(tenant_id, subject_id)
);

CREATE TABLE IF NOT EXISTS global_v16.regional_emergency_resource (
    resource_id uuid PRIMARY KEY,
    market_code text NOT NULL REFERENCES global_v16.market_registry(market_code),
    subregion text NOT NULL,
    service_type text NOT NULL,
    contact_number text NOT NULL,
    verified boolean NOT NULL DEFAULT false,
    reviewer text,
    expires_at timestamptz
);

CREATE TABLE IF NOT EXISTS global_v16.regional_plan_version (
    market_code text NOT NULL REFERENCES global_v16.market_registry(market_code),
    plan_id text NOT NULL,
    revision bigint NOT NULL CHECK (revision > 0),
    currency text NOT NULL,
    minor_unit_exponent integer NOT NULL CHECK (minor_unit_exponent >= 0),
    storefront_product_ref text NOT NULL,
    PRIMARY KEY (market_code, plan_id, revision)
);

CREATE TABLE IF NOT EXISTS global_v16.tax_policy_revision (
    market_code text NOT NULL REFERENCES global_v16.market_registry(market_code),
    revision bigint NOT NULL CHECK (revision > 0),
    merchant_of_record text NOT NULL,
    tax_rules jsonb NOT NULL,
    effective_at timestamptz NOT NULL,
    PRIMARY KEY (market_code, revision)
);

CREATE TABLE IF NOT EXISTS global_v16.currency_rate_snapshot (
    snapshot_id uuid PRIMARY KEY,
    base_currency text NOT NULL,
    quote_currency text NOT NULL,
    rate_numeric numeric(20, 8) NOT NULL CHECK (rate_numeric > 0),
    effective_at timestamptz NOT NULL
);

CREATE TABLE IF NOT EXISTS global_v16.terminology_mapping (
    mapping_id uuid PRIMARY KEY,
    system_name text NOT NULL CHECK (system_name IN ('LOINC', 'UCUM', 'SNOMED_CT', 'ICD_10', 'ICD_11', 'FHIR_R4')),
    source_code text NOT NULL,
    canonical_code text NOT NULL,
    equivalence text NOT NULL,
    reviewer text NOT NULL
);

CREATE TABLE IF NOT EXISTS global_v16.interoperability_consent (
    consent_id uuid PRIMARY KEY,
    tenant_id uuid NOT NULL,
    subject_id uuid NOT NULL,
    recipient_ref text NOT NULL,
    profile_version text NOT NULL,
    granted boolean NOT NULL,
    epoch bigint NOT NULL CHECK (epoch >= 0),
    expires_at timestamptz,
    FOREIGN KEY (tenant_id, subject_id) REFERENCES global_v16.subject_ref(tenant_id, subject_id)
);

CREATE TABLE IF NOT EXISTS global_v16.market_release_approval (
    approval_id uuid PRIMARY KEY,
    market_code text NOT NULL REFERENCES global_v16.market_registry(market_code),
    locale_tag text NOT NULL REFERENCES global_v16.locale_registry(locale_tag),
    release_digest text NOT NULL,
    approver_id text NOT NULL,
    expires_at timestamptz NOT NULL,
    status text NOT NULL CHECK (status IN ('APPROVED', 'REVOKED', 'EXPIRED'))
);

CREATE TABLE IF NOT EXISTS global_v16.regional_incident_report (
    incident_id uuid PRIMARY KEY,
    market_code text NOT NULL REFERENCES global_v16.market_registry(market_code),
    severity text NOT NULL CHECK (severity IN ('LOW', 'MEDIUM', 'HIGH', 'CRITICAL')),
    status text NOT NULL CHECK (status IN ('OPEN', 'CONTAINED', 'CAPA_ACTIVE', 'CLOSED')),
    reported_at timestamptz NOT NULL DEFAULT now()
);

-- Enable & FORCE RLS on all tenant/subject-bearing global tables
DO $$
DECLARE
    gt text;
BEGIN
    FOREACH gt IN ARRAY ARRAY[
        'subject_ref', 'data_home_assignment', 'subject_global_context',
        'travel_context_event', 'data_transfer_approval', 'interoperability_consent'
    ]
    LOOP
        EXECUTE format('ALTER TABLE global_v16.%I ENABLE ROW LEVEL SECURITY', gt);
        EXECUTE format('ALTER TABLE global_v16.%I FORCE ROW LEVEL SECURITY', gt);
        EXECUTE format(
            'DROP POLICY IF EXISTS global_tenant_rls ON global_v16.%I; ' ||
            'CREATE POLICY global_tenant_rls ON global_v16.%I ' ||
            'USING (tenant_id = nullif(current_setting(''app.tenant_id'', true), '''')::uuid) ' ||
            'WITH CHECK (tenant_id = nullif(current_setting(''app.tenant_id'', true), '''')::uuid)',
            gt, gt
        );
    END LOOP;
END $$;

COMMIT;
