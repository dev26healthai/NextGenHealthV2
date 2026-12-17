(function () {
  "use strict";

  const DEMO_HEADERS = {
    "x-actor-tenant-id": "tenant-demo",
    "x-actor-account-id": "acc-demo",
    "x-subject-id": "11111111-1111-4111-8111-111111111111",
    "Content-Type": "application/json",
  };

  async function loadClinicalGates() {
    try {
      const gates = await Promise.all(
        ["G-CL-ECG", "G-CL-E", "G-CL-M", "G-CL-D"].map((g) => fetch(`/internal/gates/${g}`).then((r) => r.json()))
      );
      document.getElementById("clinician-gates").textContent = JSON.stringify(gates, null, 2);
    } catch (_err) {
      // Offline preview safe
    }
  }

  document.getElementById("load-ips-btn")?.addEventListener("click", async () => {
    const resp = await fetch("/v1/health-summary/export", { method: "POST", headers: DEMO_HEADERS });
    const data = await resp.json();
    document.getElementById("clinician-ips").textContent = JSON.stringify(data, null, 2);
  });

  loadClinicalGates();
})();
