/**
 * ERP 嵌入换票：?erp_ticket=… → /api/auth/erp-exchange → HxSession
 * 换票成功后就地启动工作台（不整页 reload）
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

  function stripTicketFromUrl() {
    try {
      var url = new URL(location.href);
      url.searchParams.delete("erp_ticket");
      history.replaceState({}, "", url.pathname + url.search + url.hash);
    } catch (e) { /* ignore */ }
  }

  function showBootMask(text) {
    var el = document.getElementById("tradeosEmbedBoot");
    if (!el) {
      el = document.createElement("div");
      el.id = "tradeosEmbedBoot";
      el.setAttribute("role", "status");
      el.style.cssText =
        "position:fixed;inset:0;display:flex;align-items:center;justify-content:center;" +
        "background:rgba(255,255,255,.92);color:#334;font:600 14px/1.5 Segoe UI,Microsoft YaHei,sans-serif;" +
        "z-index:100000;padding:24px;text-align:center";
      (document.body || document.documentElement).appendChild(el);
    }
    el.hidden = false;
    el.style.color = "#334";
    el.textContent = text || "正在通过 ERP 登录进入工作台…";
    return el;
  }

  function hideBootMask() {
    var el = document.getElementById("tradeosEmbedBoot");
    if (el) el.hidden = true;
  }

  function fail(msg) {
    var el = showBootMask(msg || "ERP 换票失败");
    el.style.color = "#a12020";
  }

  function notifyReady() {
    window.__tradeosSessionReady = true;
    window.__tradeosEmbedExchangePending = false;
    hideBootMask();
    // 拆到下一个宏任务，避免与当前调用栈/DOM 变更重入
    setTimeout(function () {
      try {
        window.dispatchEvent(
          new CustomEvent("tradeos:session-ready", { detail: { embedded: embedded } })
        );
      } catch (e) { /* ignore */ }
      if (typeof window.__tradeosBootWorkspace === "function") {
        try {
          window.__tradeosBootWorkspace();
        } catch (e2) {
          console.error("[TradeOS] workspace boot failed", e2);
        }
      }
    }, 0);
  }

  function finishWithoutExchange() {
    stripTicketFromUrl();
    notifyReady();
  }

  if (!ticket) {
    window.__tradeosEmbedExchangePending = false;
    return;
  }

  if (!window.HxSession) {
    fail("会话模块未加载，无法完成 ERP 换票");
    window.__tradeosEmbedExchangePending = false;
    return;
  }

  // 已有本机会话时先进入工作台，避免卡在遮罩上；后台仍可换新票
  if (HxSession.isLoggedIn()) {
    window.__tradeosEmbedExchangePending = false;
    finishWithoutExchange();
    // 后台静默换票刷新 token（失败不影响已进入的工作台）
    setTimeout(function () {
      quietExchange().catch(function () { /* ignore */ });
    }, 0);
    return;
  }

  window.__tradeosEmbedExchangePending = true;
  showBootMask("正在通过 ERP 登录进入工作台…");

  function exchangeUrl() {
    return typeof window.tradeosUrl === "function"
      ? window.tradeosUrl("/api/auth/erp-exchange")
      : "/api/auth/erp-exchange";
  }

  async function quietExchange() {
    var resp = await fetch(exchangeUrl(), {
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
    if (!resp.ok || !payload || payload.success === false) return;
    var data = payload.data || {};
    if (!data.token || !data.user) return;
    HxSession.save({
      currentUser: HxSession.normalizeUser(data.user),
      isAuthenticated: true,
      authToken: data.token
    });
    HxSession.saveUiState({
      pageStage: "workspace",
      embedded: true,
      companyCode: data.company_code || ""
    });
  }

  async function exchange() {
    var ctrl = typeof AbortController !== "undefined" ? new AbortController() : null;
    var timer = setTimeout(function () {
      try {
        ctrl && ctrl.abort();
      } catch (e) { /* ignore */ }
    }, 20000);

    try {
      var resp = await fetch(exchangeUrl(), {
        method: "POST",
        headers: { "Content-Type": "application/json; charset=utf-8", Accept: "application/json" },
        body: JSON.stringify({ ticket: ticket }),
        signal: ctrl ? ctrl.signal : undefined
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
      HxSession.saveUiState({
        pageStage: "workspace",
        embedded: true,
        companyCode: data.company_code || ""
      });
      stripTicketFromUrl();
      notifyReady();
    } finally {
      clearTimeout(timer);
    }
  }

  // 延迟到下一帧再发请求，先让首屏/壳子画完，降低「页面无响应」概率
  setTimeout(function () {
    exchange().catch(function (err) {
      console.error("[TradeOS] erp-exchange failed", err);
      window.__tradeosEmbedExchangePending = false;
      var msg = (err && err.name === "AbortError")
        ? "ERP 换票超时，请关闭后重试"
        : ((err && err.message) || "ERP 换票失败");
      fail(msg);
    });
  }, 0);
})();
