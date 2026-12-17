import React, { useState } from "react";
import type { ResolvedTheme } from "../../../packages/design-system/index";
import type { HealthPlatformClient, TrustedGlobalContext } from "../api/client";

export interface SettingsLocaleScreenProps {
  theme: ResolvedTheme;
  client: HealthPlatformClient;
}

export const SettingsLocaleScreen: React.FC<SettingsLocaleScreenProps> = ({ theme, client }) => {
  const [ctx, setCtx] = useState<TrustedGlobalContext | null>(null);

  const switchLocale = async (tag: string) => {
    const next = await client.updatePreferences({ uiLocale: tag, conversationLocale: tag });
    setCtx(next);
  };

  const simulateTravelDe = async () => {
    const next = await client.updateTravelContext({
      currentCountry: "DE",
      ianaTimezone: "Europe/Berlin",
    });
    setCtx(next);
  };

  return (
    <section
      aria-label="Language and Residency Settings"
      style={{
        backgroundColor: theme.colors.surface,
        color: theme.colors.textPrimary,
        direction: theme.direction,
        paddingStart: theme.spacing.insetStart,
        paddingEnd: theme.spacing.insetEnd,
      }}
    >
      <button type="button" onClick={() => switchLocale("ar-AE")} style={{ marginEnd: theme.spacing.sm }}>
        Switch UI to Arabic (RTL)
      </button>
      <button type="button" onClick={simulateTravelDe}>
        Simulate Travel to DE (Preserve Home Cell)
      </button>
      {ctx && (
        <dl style={{ marginTop: theme.spacing.md, paddingStart: theme.spacing.sm }}>
          <dt>UI Locale</dt>
          <dd style={{ marginStart: theme.spacing.sm }}>{ctx.ui_locale}</dd>
          <dt>Immutable Data Home Cell</dt>
          <dd style={{ marginStart: theme.spacing.sm }}>{ctx.data_home_cell}</dd>
          <dt>Billing Storefront Country</dt>
          <dd style={{ marginStart: theme.spacing.sm }}>{ctx.storefront_country}</dd>
        </dl>
      )}
    </section>
  );
};
