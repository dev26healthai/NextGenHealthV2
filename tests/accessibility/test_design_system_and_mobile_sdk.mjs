import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

import {
  buildTheme,
  contrastRatio,
  loadTokens,
  resolveDirection,
} from "../../packages/design-system/index.mjs";
import {
  HealthPlatformClient,
  ProblemDetailError,
  REAL_HEALTHKIT_ENABLED,
  REAL_HEALTH_CONNECT_ENABLED,
  SYNTHETIC_ONLY,
} from "../../apps/mobile/src/api/client.mjs";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const REPO_ROOT = path.resolve(__dirname, "..", "..");

test("Design system meets WCAG 2.2 AA/AAA contrast and logical RTL spacing", () => {
  const tokens = loadTokens();
  const tokenText = JSON.stringify(tokens);
  assert.equal(/\b(marginLeft|marginRight|paddingLeft|paddingRight|insetLeft|insetRight)\b/.test(tokenText), false);

  for (const mode of ["light", "dark", "highContrast"]) {
    const theme = buildTheme(mode, mode === "dark" ? "ar-AE" : "en-IN", true);
    const minRatio = mode === "highContrast" ? 7.0 : 4.5;
    const c = theme.colors;

    assert.ok(contrastRatio(c.textPrimary, c.surface) >= minRatio, `${mode} textPrimary vs surface`);
    assert.ok(contrastRatio(c.textSecondary, c.surface) >= minRatio, `${mode} textSecondary vs surface`);
    assert.ok(contrastRatio(c.textPrimary, c.surfaceElevated) >= minRatio, `${mode} textPrimary vs surfaceElevated`);
    assert.ok(contrastRatio(c.accentOnPrimary, c.accentPrimary) >= minRatio, `${mode} accentOnPrimary vs accentPrimary`);
    assert.ok(contrastRatio(c.dangerText, c.dangerSurface) >= minRatio, `${mode} dangerText vs dangerSurface`);
    assert.ok(contrastRatio(c.borderSubtle, c.surfaceElevated) >= 3.0, `${mode} borderSubtle UI contrast`);
  }

  assert.equal(resolveDirection("ar-AE"), "rtl");
  assert.equal(resolveDirection("he-IL"), "rtl");
  assert.equal(resolveDirection("en-IN"), "ltr");
  assert.equal(buildTheme("light", "ar-AE").isRtl, true);
});

test("Mobile SDK enforces SYNTHETIC_ONLY, OpenAPI paths, and RFC 9457 errors", async () => {
  assert.equal(SYNTHETIC_ONLY, true);
  assert.equal(REAL_HEALTHKIT_ENABLED, false);
  assert.equal(REAL_HEALTH_CONNECT_ENABLED, false);

  const openapi = JSON.parse(
    fs.readFileSync(path.join(REPO_ROOT, "contracts", "openapi.json"), "utf8")
  );
  const specPaths = new Set(Object.keys(openapi.paths));
  const calls = [];

  const mockFetch = async (url, init) => {
    calls.push({ url, method: init.method, headers: init.headers, body: init.body });
    if (url.endsWith("/v1/clinical/ecg")) {
      return {
        ok: false,
        status: 403,
        json: async () => ({
          code: "CLINICAL_GATE_NOT_PASSED",
          detail: "Denied by default",
          request_id: "req-1",
          retryable: false,
        }),
      };
    }
    return {
      ok: true,
      status: 200,
      json: async () => ({
        insight_id: "ins-1",
        actions: [{ action_id: "log_context" }],
        ui_locale: "ar-AE",
        data_home_cell: "cell-in-synthetic",
        storefront_country: "IN",
      }),
    };
  };

  const client = new HealthPlatformClient({
    baseUrl: "http://127.0.0.1:8000",
    tenantId: "tenant-demo",
    accountId: "acc-demo",
    subjectId: "11111111-1111-4111-8111-111111111111",
    fetchImpl: mockFetch,
  });

  const insight = await client.getTodayInsight();
  assert.equal(insight.insight_id, "ins-1");
  await client.getTodayActions();
  await client.submitActionFeedback("log_context", { useful: true, completed: true });
  await client.updatePreferences({ uiLocale: "ar-AE" });
  const travel = await client.updateTravelContext({ currentCountry: "DE", ianaTimezone: "Europe/Berlin" });
  assert.equal(travel.data_home_cell, "cell-in-synthetic");

  for (const c of calls) {
    assert.equal(c.headers["x-synthetic-only"], "true");
    assert.equal(c.headers["x-actor-tenant-id"], "tenant-demo");
  }

  for (const route of ["/v1/insights/today", "/v1/actions/today", "/v1/me/preferences", "/v1/me/travel-context"]) {
    assert.ok(specPaths.has(route), `Missing OpenAPI route ${route}`);
  }

  await assert.rejects(
    async () => client._request("POST", "/v1/clinical/ecg", {}),
    (err) => {
      assert.ok(err instanceof ProblemDetailError);
      assert.equal(err.status, 403);
      assert.equal(err.code, "CLINICAL_GATE_NOT_PASSED");
      assert.equal(err.retryable, false);
      return true;
    }
  );
});
