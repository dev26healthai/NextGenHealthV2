export declare const SYNTHETIC_ONLY: true;
export declare const REAL_HEALTH_CONNECT_ENABLED: false;
export declare const REAL_HEALTHKIT_ENABLED: false;

export class ProblemDetailError extends Error {
  status: number;
  code: string;
  detail: string;
  requestId: string;
  retryable: boolean;
  constructor(status: number, problem: Record<string, unknown>);
}

export interface ClientConfig {
  baseUrl?: string;
  tenantId: string;
  accountId: string;
  subjectId: string;
  fetchImpl?: typeof fetch;
}

export interface TrustedGlobalContext {
  ui_locale: string;
  conversation_locale: string;
  residence_country: string;
  current_country: string;
  storefront_country: string;
  currency: string;
  jurisdiction: string;
  data_home_cell: string;
  iana_timezone: string;
  context_revision: number;
}

export class HealthPlatformClient {
  constructor(config: ClientConfig);
  getTodayInsight(): Promise<Record<string, unknown>>;
  getTodayActions(): Promise<{ actions: Array<Record<string, unknown>> }>;
  submitActionFeedback(
    actionId: string,
    feedback: { useful: boolean; completed?: boolean }
  ): Promise<Record<string, unknown>>;
  getBaseline(metric: string): Promise<Record<string, unknown>>;
  getForecasts(): Promise<Record<string, unknown>>;
  getRelationships(): Promise<Record<string, unknown>>;
  askCompanion(text: string): Promise<Record<string, unknown>>;
  recordConsent(args: {
    purpose: string;
    scopes?: string[];
    policyVersion?: string;
    granted?: boolean;
  }): Promise<Record<string, unknown>>;
  getCapabilities(): Promise<Record<string, unknown>>;
  getGlobalContext(): Promise<TrustedGlobalContext>;
  updatePreferences(args: {
    uiLocale?: string;
    conversationLocale?: string;
  }): Promise<TrustedGlobalContext>;
  updateTravelContext(args: {
    currentCountry: string;
    ianaTimezone: string;
  }): Promise<TrustedGlobalContext>;
  exportHealthSummary(): Promise<Record<string, unknown>>;
  requestPrivacyDelete(scope?: string): Promise<Record<string, unknown>>;
  getGateStatus(gateId: string): Promise<Record<string, unknown>>;
}
