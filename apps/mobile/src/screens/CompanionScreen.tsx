import React, { useState } from "react";
import type { ResolvedTheme } from "../../../packages/design-system/index";
import type { HealthPlatformClient } from "../api/client";

export interface CompanionScreenProps {
  theme: ResolvedTheme;
  client: HealthPlatformClient;
}

export const CompanionScreen: React.FC<CompanionScreenProps> = ({ theme, client }) => {
  const [query, setQuery] = useState("");
  const [reply, setReply] = useState<Record<string, unknown> | null>(null);

  const sendQuestion = async () => {
    if (!query.trim()) return;
    const res = await client.askCompanion(query);
    setReply(res);
  };

  const isUrgent = reply?.status === "URGENT_GUIDANCE";

  return (
    <section
      aria-label="Grounded Companion"
      style={{
        backgroundColor: theme.colors.surface,
        color: theme.colors.textPrimary,
        direction: theme.direction,
        paddingStart: theme.spacing.insetStart,
        paddingEnd: theme.spacing.insetEnd,
      }}
    >
      <p style={{ color: theme.colors.textSecondary }}>
        Ask bounded questions grounded in your verified metrics. Urgent symptoms bypass billing and AI automatically.
      </p>
      <input
        aria-label="Companion question"
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        style={{ marginEnd: theme.spacing.sm }}
      />
      <button type="button" onClick={sendQuestion}>
        Ask Companion
      </button>
      {reply && (
        <div
          role={isUrgent ? "alert" : "status"}
          style={{
            marginTop: theme.spacing.md,
            backgroundColor: isUrgent ? theme.colors.dangerSurface : theme.colors.surfaceElevated,
            color: isUrgent ? theme.colors.dangerText : theme.colors.textPrimary,
            paddingStart: theme.spacing.md,
            paddingEnd: theme.spacing.md,
          }}
        >
          <div>Status: {String(reply.status ?? "")}</div>
          <div>{String(reply.message ?? "")}</div>
        </div>
      )}
    </section>
  );
};
