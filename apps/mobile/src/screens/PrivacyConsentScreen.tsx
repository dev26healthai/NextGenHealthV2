import React, { useState } from "react";
import type { ResolvedTheme } from "../../../packages/design-system/index";
import type { HealthPlatformClient } from "../api/client";

export interface PrivacyConsentScreenProps {
  theme: ResolvedTheme;
  client: HealthPlatformClient;
}

export const PrivacyConsentScreen: React.FC<PrivacyConsentScreenProps> = ({ theme, client }) => {
  const [statusLog, setStatusLog] = useState<string>("Ready (synthetic-only privacy controls)");

  const revokeCompanion = async () => {
    const res = await client.recordConsent({ purpose: "companion", scopes: [], granted: false });
    setStatusLog(`Consent revoked at epoch ${String(res.epoch ?? "")}`);
  };

  const exportIps = async () => {
    const bundle = await client.exportHealthSummary();
    setStatusLog(`Exported FHIR IPS Bundle ${String(bundle.id ?? "")}`);
  };

  const requestDelete = async () => {
    const res = await client.requestPrivacyDelete("all");
    setStatusLog(`Privacy delete job ${String(res.job_id ?? "")}: ${String(res.state ?? "")}`);
  };

  return (
    <section
      aria-label="Privacy and Consent"
      style={{
        backgroundColor: theme.colors.surface,
        color: theme.colors.textPrimary,
        direction: theme.direction,
        paddingStart: theme.spacing.insetStart,
        paddingEnd: theme.spacing.insetEnd,
      }}
    >
      <button type="button" onClick={revokeCompanion} style={{ marginEnd: theme.spacing.sm }}>
        Revoke Companion Consent
      </button>
      <button type="button" onClick={exportIps} style={{ marginEnd: theme.spacing.sm }}>
        Export FHIR IPS
      </button>
      <button type="button" onClick={requestDelete}>
        Delete Synthetic Data
      </button>
      <p role="status" style={{ marginTop: theme.spacing.md, color: theme.colors.textSecondary }}>
        {statusLog}
      </p>
    </section>
  );
};
