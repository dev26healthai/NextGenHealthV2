(function () {
  "use strict";

  const ADMIN_HEADERS = {
    "x-admin-role": "release_operator",
    "x-admin-mfa": "verified",
    "Content-Type": "application/json",
  };

  async function adminApi(path, opts) {
    const resp = await fetch(path, { headers: ADMIN_HEADERS, ...opts });
    return resp.json();
  }

  async function loadCompat() {
    try {
      const data = await adminApi("/v1/admin/compatibility");
      document.getElementById("compat-output").textContent = JSON.stringify(data, null, 2);
    } catch (_err) {
      // Offline preview safe
    }
  }

  document.getElementById("kill-forecast-btn")?.addEventListener("click", async () => {
    const res = await adminApi("/v1/admin/features/forecast.basic/kill", {
      method: "POST",
      body: JSON.stringify({ killed: true }),
    });
    document.getElementById("kill-output").textContent = JSON.stringify(res, null, 2);
  });

  document.getElementById("restore-forecast-btn")?.addEventListener("click", async () => {
    const res = await adminApi("/v1/admin/features/forecast.basic/kill", {
      method: "POST",
      body: JSON.stringify({ killed: false }),
    });
    document.getElementById("kill-output").textContent = JSON.stringify(res, null, 2);
  });

  document.getElementById("promote-a-btn")?.addEventListener("click", async () => {
    const res = await adminApi("/v1/admin/cohorts/cohort-A/promote", {
      method: "POST",
      body: JSON.stringify({ expected_generation: 1, artifact_digest: "sha256:a2" }),
    });
    document.getElementById("cohort-output").textContent = JSON.stringify(res, null, 2);
  });

  document.getElementById("rollback-a-btn")?.addEventListener("click", async () => {
    const res = await adminApi("/v1/admin/cohorts/cohort-A/rollback", {
      method: "POST",
      body: JSON.stringify({}),
    });
    document.getElementById("cohort-output").textContent = JSON.stringify(res, null, 2);
  });

  loadCompat();
})();
