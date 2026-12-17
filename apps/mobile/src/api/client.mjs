/**
 * Typed OpenAPI 3.1.0 Mobile API Client (SYNTHETIC_ONLY=true, zero raw health payload logging).
 */

export const SYNTHETIC_ONLY = true;
export const REAL_HEALTH_CONNECT_ENABLED = false;
export const REAL_HEALTHKIT_ENABLED = false;

export class ProblemDetailError extends Error {
  constructor(status, problem) {
    super(problem?.detail || `HTTP ${status}`);
    this.name = "ProblemDetailError";
    this.status = status;
    this.code = problem?.code || "UNKNOWN_PROBLEM";
    this.detail = problem?.detail || "Request failed";
    this.requestId = problem?.request_id || "unknown";
    this.retryable = Boolean(problem?.retryable);
  }
}

export class HealthPlatformClient {
  constructor({
    baseUrl = "http://127.0.0.1:8000",
    tenantId,
    accountId,
    subjectId,
    fetchImpl = globalThis.fetch,
  }) {
    if (!tenantId || !accountId || !subjectId) {
      throw new Error("tenantId, accountId, and subjectId are required.");
    }
    this.baseUrl = String(baseUrl).replace(/\/+$/, "");
    this.tenantId = tenantId;
    this.accountId = accountId;
    this.subjectId = subjectId;
    this.fetchImpl = fetchImpl;
  }

  _headers(extra = {}) {
    return {
      "Content-Type": "application/json",
      "x-actor-tenant-id": this.tenantId,
      "x-actor-account-id": this.accountId,
      "x-subject-id": this.subjectId,
      "x-synthetic-only": "true",
      ...extra,
    };
  }

  async _request(method, routePath, body) {
    if (!this.fetchImpl) {
      throw new Error("No fetch implementation configured.");
    }
    const init = {
      method,
      headers: this._headers(),
    };
    if (body !== undefined) {
      init.body = JSON.stringify(body);
    }
    const resp = await this.fetchImpl(`${this.baseUrl}${routePath}`, init);
    const payload = await resp.json().catch(() => ({}));
    if (!resp.ok) {
      throw new ProblemDetailError(resp.status, payload);
    }
    return payload;
  }

  getTodayInsight() {
    return this._request("GET", "/v1/insights/today");
  }

  getTodayActions() {
    return this._request("GET", "/v1/actions/today");
  }

  submitActionFeedback(actionId, feedback) {
    return this._request("POST", `/v1/actions/${encodeURIComponent(actionId)}/feedback`, feedback);
  }

  getBaseline(metric) {
    return this._request("GET", `/v1/baselines/${encodeURIComponent(metric)}`);
  }

  getForecasts() {
    return this._request("GET", "/v1/forecasts");
  }

  getRelationships() {
    return this._request("GET", "/v1/relationships");
  }

  askCompanion(text) {
    return this._request("POST", "/v1/companion/messages", { text });
  }

  recordConsent({ purpose, scopes = [], policyVersion = "v1.6-synthetic", granted = true }) {
    return this._request("POST", "/v1/consents", {
      purpose,
      scopes,
      policy_version: policyVersion,
      granted,
    });
  }

  getCapabilities() {
    return this._request("GET", "/v1/me/capabilities");
  }

  getGlobalContext() {
    return this._request("GET", "/v1/me/global-context");
  }

  updatePreferences({ uiLocale, conversationLocale }) {
    return this._request("PATCH", "/v1/me/preferences", {
      ui_locale: uiLocale ?? null,
      conversation_locale: conversationLocale ?? null,
    });
  }

  updateTravelContext({ currentCountry, ianaTimezone }) {
    return this._request("POST", "/v1/me/travel-context", {
      current_country: currentCountry,
      iana_timezone: ianaTimezone,
    });
  }

  exportHealthSummary() {
    return this._request("POST", "/v1/health-summary/export");
  }

  requestPrivacyDelete(scope = "all") {
    return this._request("POST", "/v1/privacy/delete", { scope });
  }

  getGateStatus(gateId) {
    return this._request("GET", `/internal/gates/${encodeURIComponent(gateId)}`);
  }
}
