(function () {
  "use strict";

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

  if (localeSelect) {
    localeSelect.addEventListener("change", async () => {
      const tag = localeSelect.value;
      document.documentElement.lang = tag;
      document.documentElement.dir = tag === "ar-AE" ? "rtl" : "ltr";
      try {
        const resp = await fetch(`/v1/localization/manifest?locale=${encodeURIComponent(tag)}`);
        if (resp.ok) {
          const pack = await resp.json();
          const notice = document.getElementById("status-notice");
          if (notice && pack.messages && pack.messages["status.synthetic_notice"]) {
            notice.textContent = pack.messages["status.synthetic_notice"];
          }
        }
      } catch (_err) {
        // Offline static preview remains functional
      }
    });
  }

  async function loadPublicGovernance() {
    const gatesEl = document.getElementById("gates-content");
    const plansEl = document.getElementById("plans-content");
    try {
      const plansResp = await fetch("/v1/plans?market_code=IN");
      if (plansResp.ok && plansEl) {
        const data = await plansResp.json();
        plansEl.textContent = JSON.stringify(data.plans, null, 2);
      }
      const g0 = await fetch("/internal/gates/G0");
      if (g0.ok && gatesEl) {
        const gData = await g0.json();
        gatesEl.textContent = `Gate G0: status=${gData.status}, allowed=${gData.allowed}, reason=${gData.reason_code}`;
      }
    } catch (_err) {
      if (gatesEl) gatesEl.textContent = "All 21 gates remain NOT_PASSED (offline preview).";
    }
  }

  loadPublicGovernance();
})();
