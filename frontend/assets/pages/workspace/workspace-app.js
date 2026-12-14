/**
 * HX TradeOS 工作台主壳（原生 JS，无 Vue）
 * tabs: agent | dashboard | crm | brain
 */
(function () {
  "use strict";

  var _erpTicket = new URLSearchParams(location.search || "").get("erp_ticket");
  if (_erpTicket) {
    // 等待 erp-embed-boot.js 换票，避免抢先跳登录
    return;
  }
  if (!window.HxSession || !HxSession.isLoggedIn()) {
    location.replace("./login.html?next=" + encodeURIComponent(location.pathname + location.search));
    return;
  }

  var D = window.HxDom;
  var state = {
    activeTab: "agent",
    mailboxNotice: ""
  };

  var TABS = ["agent", "dashboard", "crm", "brain"];

  function tabFromUrl() {
    var t = new URLSearchParams(location.search).get("tab") || "agent";
    return TABS.indexOf(t) >= 0 ? t : "agent";
  }

  function syncUrl(tab) {
    var url = new URL(location.href);
    url.searchParams.set("stage", "workspace");
    url.searchParams.set("tab", tab);
    history.replaceState({}, "", url.pathname + url.search);
  }

  function setActiveTab(tab) {
    if (TABS.indexOf(tab) < 0) tab = "agent";
    state.activeTab = tab;
    syncUrl(tab);
    HxSession.saveUiState({ pageStage: "workspace", activeTab: tab });

    var titles = {
      agent: ["客户发现", "搜索、筛选并沉淀海外买家"],
      dashboard: ["客户资产中台", "按批次管理已沉淀客户资产"],
      crm: ["CRM 客户池", "分配客户、记录触达并推进跟进"],
      brain: ["企业大脑", "为客户发现、邮件生成与销售 Agent 提供统一知识基座"]
    };
    D.setText(document.getElementById("wsTitle"), titles[tab][0]);
    D.setText(document.getElementById("wsDesc"), titles[tab][1]);

    D.qsa("[data-ws-tab]").forEach(function (btn) {
      btn.classList.toggle("is-active", btn.getAttribute("data-ws-tab") === tab);
    });
    D.qsa("[data-ws-panel]").forEach(function (panel) {
      var on = panel.getAttribute("data-ws-panel") === tab;
      panel.hidden = !on;
    });

    window.dispatchEvent(new CustomEvent("tradeos:workspace-tab", { detail: { tab: tab } }));
    if (tab === "crm") {
      window.dispatchEvent(new CustomEvent("tradeos:crm-activate"));
    }
  }

  function bindChrome() {
    D.qsa("[data-ws-tab]").forEach(function (btn) {
      D.on(btn, "click", function () {
        setActiveTab(btn.getAttribute("data-ws-tab"));
      });
    });
    D.on(document.getElementById("btnLogout"), "click", function () {
      HxSession.clear();
      location.href = "./login.html";
    });
    D.on(document.getElementById("btnTaskCenter"), "click", function () {
      location.href = "./task-center.html";
    });
    D.on(document.getElementById("btnAnalytics"), "click", function () {
      location.href = "./dashboard.html";
    });
    D.on(document.getElementById("btnErp"), "click", function () {
      location.href = "./erp-customers.html";
    });

    window.addEventListener("tradeos:navigate-tab", function (event) {
      var tab = String((event.detail && event.detail.tab) || "");
      if (TABS.indexOf(tab) >= 0) setActiveTab(tab);
    });
  }

  function boot() {
    bindChrome();
    setActiveTab(tabFromUrl());
    document.body.classList.add("tradeos-shell-visible");
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})();
