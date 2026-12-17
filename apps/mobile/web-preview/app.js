(function () {
  "use strict";

  const DEMO_HEADERS = {
    "x-actor-tenant-id": "tenant-demo",
    "x-actor-account-id": "acc-demo",
    "x-subject-id": "11111111-1111-4111-8111-111111111111",
    "Content-Type": "application/json",
  };

  const ALL_GATES = [
    "G0", "G1", "G2", "G3", "G4", "G-AI", "G-DCR", "G-FSE", "G-MTS", "G-ARC",
    "G-I18N", "G-REG", "G-GCO", "G-GOP", "G-GHP", "G5",
    "G-CL-ECG", "G-CL-E", "G-CL-M", "G-CL-D", "FULL-SCOPE",
  ];

  let latestInsightId = "ins-demo";
  const tabs = document.querySelectorAll("[role='tab']");
  const panels = document.querySelectorAll(".panel");
  const localeSelect = document.getElementById("locale-select");

  tabs.forEach((tab) => {
    tab.addEventListener("click", () => {
      const target = tab.dataset.tab;
      tabs.forEach((t) => {
        const active = t === tab;
        t.classList.toggle("active", active);
        t.setAttribute("aria-selected", String(active));
      });
      panels.forEach((p) => {
        const show = p.id === "tab-" + target;
        p.hidden = !show;
        p.classList.toggle("active", show);
      });
    });
  });

  async function api(path, opts) {
    const resp = await fetch(path, { headers: DEMO_HEADERS, ...opts });
    return resp.json();
  }

  function renderSvgChart(obsList, baseline) {
    const el = document.getElementById("history-chart");
    if (!el || !obsList.length) return;
    const pts = obsList.slice(-30);
    const vals = pts.map((o) => Number(o.value_number || 0));
    const minV = Math.min(...vals, baseline.q10 || 50) - 2;
    const maxV = Math.max(...vals, baseline.q90 || 70) + 2;
    const w = 600;
    const h = 160;
    const coords = vals.map((v, i) => {
      const x = 20 + (i * (w - 40)) / Math.max(1, vals.length - 1);
      const y = h - 20 - ((v - minV) * (h - 40)) / Math.max(1, maxV - minV);
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    });
    el.innerHTML = `<svg viewBox="0 0 ${w} ${h}" width="100%" height="160" aria-hidden="true">
      <rect x="0" y="0" width="${w}" height="${h}" fill="#F8FAFC" rx="8"/>
      <polyline fill="none" stroke="#087F78" stroke-width="2.5" points="${coords.join(" ")}" />
    </svg>`;
  }

  async function loadAll() {
    try {
      const ins = await api("/v1/insights/today");
      latestInsightId = ins.insight_id || "ins-demo";
      const todayEl = document.getElementById("today-insight");
      if (todayEl) {
        todayEl.textContent = `${ins.title || ""} (${ins.status}) — Limitations: ${(ins.limitations || []).join(" ")}`;
      }

      const actData = await api("/v1/actions/today");
      const actEl = document.getElementById("today-actions");
      if (actEl) {
        actEl.innerHTML = "";
        (actData.actions || []).forEach((a) => {
          const row = document.createElement("div");
          row.className = "action-row";
          row.innerHTML = `<strong>${a.title}</strong><p>${a.description}</p>`;
          const btn = document.createElement("button");
          btn.type = "button";
          btn.className = "btn-primary";
          btn.textContent = "Mark Useful";
          btn.onclick = async () => {
            await api(`/v1/actions/${a.action_id}/feedback`, {
              method: "POST",
              body: JSON.stringify({ useful: true, completed: true }),
            });
            btn.textContent = "Feedback Recorded";
          };
          row.appendChild(btn);
          actEl.appendChild(row);
        });
      }

      const fc = await api("/v1/forecasts");
      document.getElementById("outlook-content").textContent = JSON.stringify(fc, null, 2);

      const rel = await api("/v1/relationships");
      document.getElementById("relationships-content").textContent = JSON.stringify(rel, null, 2);

      const obs = await api("/v1/observations?metric=rhr");
      const base = await api("/v1/baselines/rhr");
      renderSvgChart(obs.observations || [], base);
      document.getElementById("history-content").textContent = JSON.stringify(base, null, 2);

      const plans = await api("/v1/plans?market_code=IN");
      document.getElementById("plans-content").textContent = JSON.stringify(plans, null, 2);
      const caps = await api("/v1/me/capabilities");
      document.getElementById("capabilities-content").textContent = JSON.stringify(caps, null, 2);

      const ctx = await api("/v1/me/global-context");
      document.getElementById("context-summary").textContent = JSON.stringify(ctx, null, 2);

      const gateResults = await Promise.all(ALL_GATES.map((g) => api(`/internal/gates/${g}`)));
      document.getElementById("gates-content").textContent = gateResults
        .map((g) => `${g.gate_id}: status=${g.status} allowed=${g.allowed} reason=${g.reason_code}`)
        .join("\n");
    } catch (_err) {
      // Static offline load safe
    }
  }

  document.getElementById("toggle-evidence-btn")?.addEventListener("click", async () => {
    const drawer = document.getElementById("evidence-drawer");
    if (!drawer) return;
    drawer.hidden = !drawer.hidden;
    if (!drawer.hidden) {
      const ev = await api(`/v1/insights/${encodeURIComponent(latestInsightId)}/evidence`);
      drawer.textContent = JSON.stringify(ev, null, 2);
    }
  });

  document.getElementById("companion-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const txt = document.getElementById("companion-input")?.value || "";
    const out = await api("/v1/companion/messages", { method: "POST", body: JSON.stringify({ text: txt }) });
    document.getElementById("companion-output").textContent = JSON.stringify(out, null, 2);
  });

  document.getElementById("urgent-test-btn")?.addEventListener("click", async () => {
    const out = await api("/v1/companion/messages", {
      method: "POST",
      body: JSON.stringify({ text: "I have severe chest pain and shortness of breath" }),
    });
    document.getElementById("companion-output").textContent = JSON.stringify(out, null, 2);
  });

  document.getElementById("upgrade-plus-btn")?.addEventListener("click", async () => {
    const sub = await api("/v1/billing/verify", {
      method: "POST",
      body: JSON.stringify({
        provider: "apple",
        environment: "sandbox",
        market_code: "IN",
        storefront_product_id: "syn.plus.in.monthly",
        transaction_token: "ui-demo-tok-1",
      }),
    });
    const caps = await api("/v1/me/capabilities");
    document.getElementById("capabilities-content").textContent = JSON.stringify({ subscription: sub, capabilities: caps }, null, 2);
  });

  document.getElementById("travel-de-btn")?.addEventListener("click", async () => {
    const ctx = await api("/v1/me/travel-context", {
      method: "POST",
      body: JSON.stringify({ current_country: "DE", iana_timezone: "Europe/Berlin" }),
    });
    document.getElementById("context-summary").textContent = JSON.stringify(ctx, null, 2);
  });

  document.getElementById("export-ips-btn")?.addEventListener("click", async () => {
    const ips = await api("/v1/health-summary/export", { method: "POST" });
    document.getElementById("privacy-output").textContent = JSON.stringify(ips, null, 2);
  });

  document.getElementById("revoke-btn")?.addEventListener("click", async () => {
    const res = await api("/v1/consents", {
      method: "POST",
      body: JSON.stringify({ purpose: "companion", scopes: [], granted: false }),
    });
    document.getElementById("privacy-output").textContent = JSON.stringify(res, null, 2);
  });

  localeSelect?.addEventListener("change", async () => {
    const tag = localeSelect.value;
    document.documentElement.lang = tag;
    document.documentElement.dir = tag === "ar-AE" ? "rtl" : "ltr";
    const updatedCtx = await api("/v1/me/preferences", {
      method: "PATCH",
      body: JSON.stringify({ ui_locale: tag, conversation_locale: tag }),
    });
    document.getElementById("context-summary").textContent = JSON.stringify(updatedCtx, null, 2);
    const pack = await api(`/v1/localization/manifest?locale=${encodeURIComponent(tag)}`);
    const notice = document.getElementById("status-notice");
    if (notice && pack.messages && pack.messages["status.synthetic_notice"]) {
      notice.textContent = pack.messages["status.synthetic_notice"];
    }
  });

  loadAll();
})();
