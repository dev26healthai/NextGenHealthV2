import React, { useState } from "react";
import type { ResolvedTheme } from "../../../packages/design-system/index";
import type { HealthPlatformClient } from "../api/client";

export interface TodayScreenProps {
  theme: ResolvedTheme;
  client: HealthPlatformClient;
}

export const TodayScreen: React.FC<TodayScreenProps> = ({ theme, client }) => {
  const [insight, setInsight] = useState<Record<string, unknown> | null>(null);
  const [actions, setActions] = useState<Array<Record<string, unknown>>>([]);
  const [showEvidence, setShowEvidence] = useState(false);

  const loadToday = async () => {
    const [insRes, actRes] = await Promise.all([
      client.getTodayInsight(),
      client.getTodayActions(),
    ]);
    setInsight(insRes);
    setActions(actRes.actions ?? []);
  };

  return (
    <section
      aria-label="Today Summary"
      style={{
        backgroundColor: theme.colors.surface,
        color: theme.colors.textPrimary,
        direction: theme.direction,
        paddingStart: theme.spacing.insetStart,
        paddingEnd: theme.spacing.insetEnd,
      }}
    >
      <div
        role="banner"
        style={{
          backgroundColor: theme.colors.surfaceElevated,
          borderColor: theme.colors.borderSubtle,
          marginBottom: theme.spacing.md,
          paddingStart: theme.spacing.md,
          paddingEnd: theme.spacing.md,
        }}
      >
        <strong>SYNTHETIC MODE ONLY</strong> — Wellness explanations only; not medical advice.
      </div>
      <button type="button" onClick={loadToday} style={{ marginEnd: theme.spacing.sm }}>
        Refresh Synthetic Briefing
      </button>
      <button type="button" onClick={() => setShowEvidence((v) => !v)}>
        {showEvidence ? "Hide Evidence Drawer" : "Show Evidence Drawer"}
      </button>
      {insight && (
        <article style={{ marginTop: theme.spacing.md }}>
          <h2>{String(insight.title ?? "Daily Summary")}</h2>
          {showEvidence && <pre>{JSON.stringify(insight.evidence_ids ?? [], null, 2)}</pre>}
        </article>
      )}
      <ul style={{ paddingStart: theme.spacing.md }}>
        {actions.map((a) => (
          <li key={String(a.action_id)} style={{ marginBottom: theme.spacing.sm }}>
            <span>{String(a.title ?? "")}</span>
            <button
              type="button"
              style={{ marginStart: theme.spacing.sm }}
              onClick={() => client.submitActionFeedback(String(a.action_id), { useful: true, completed: true })}
            >
              Useful
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
};
