/**
 * ERP 嵌入换票：?erp_ticket=… → /api/auth/erp-exchange → HxSession
 */
(function () {
  "use strict";

  var params = new URLSearchParams(location.search || "");
  var ticket = (params.get("erp_ticket") || "").trim();
  var embedded = params.get("embedded") === "1";

  if (embedded) {
    document.documentElement.classList.add("tradeos-embedded");
    try {
      document.body && document.body.classList.add("tradeos-embedded");
    } catch (e) { /* ignore */ }
  }

  if (!ticket || !window.HxSession) return;

  function stripTicketFromUrl() {
    var url = new URL(location.href);
    url.searchParams.delete("erp_ticket");
    history.replaceState({}, "", url.pathname + url.search + url.hash);
  }

  async function exchange() {
    var exchangeUrl =
      typeof window.tradeosUrl === "function"
        ? window.tradeosUrl("/api/auth/erp-exchange")
        : "/api/auth/erp-exchange";
    var resp = await fetch(exchangeUrl, {
      method: "POST",
      headers: { "Content-Type": "application/json; charset=utf-8", Accept: "application/json" },
      body: JSON.stringify({ ticket: ticket })
    });
    var payload = null;
    try {
      payload = await resp.json();
    } catch (e) {
      payload = null;
    }
    if (!resp.ok || !payload || payload.success === false) {
      throw new Error((payload && (payload.detail || payload.message)) || "ERP 换票失败");
    }
    var data = payload.data || {};
    if (!data.token || !data.user) throw new Error("换票返回缺少 token/user");
    HxSession.save({
      currentUser: HxSession.normalizeUser(data.user),
      isAuthenticated: true,
      authToken: data.token
    });
    HxSession.saveUiState({ pageStage: "workspace", embedded: true, companyCode: data.company_code || "" });
    stripTicketFromUrl();
    // 去掉 ticket 后整页重载，让 workspace-app 以已登录态启动
    location.reload();
  }

  exchange().catch(function (err) {
    console.error("[TradeOS] erp-exchange failed", err);
    var msg = (err && err.message) || "ERP 换票失败";
    var el = document.createElement("div");
    el.setAttribute("role", "alert");
    el.style.cssText =
      "position:fixed;inset:0;display:flex;align-items:center;justify-content:center;" +
      "background:#fff;color:#a12020;font:600 14px/1.5 Segoe UI,Microsoft YaHei,sans-serif;z-index:99999;padding:24px;text-align:center";
    el.textContent = msg;
    document.body.appendChild(el);
  });
})();
