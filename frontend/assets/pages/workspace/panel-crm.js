/**
 * CRM 客户池面板（原生，列表精简版）
 */
(function () {
  "use strict";

  var D = window.HxDom;
  var state = { loading: false, items: [], total: 0, keyword: "", error: "", loaded: false };

  async function requestJson(url) {
    var response = await fetch(url);
    var data = await response.json();
    if (!response.ok || data.success === false) {
      throw new Error(data.detail || data.message || "请求失败");
    }
    return data;
  }

  function render() {
    D.setText(document.getElementById("crmTotal"), String(state.total || 0));
    var empty = document.getElementById("crmEmpty");
    var body = document.getElementById("crmTableBody");
    if (state.loading) {
      D.show(empty, true);
      D.setText(empty, "加载中…");
      return;
    }
    if (state.error) {
      D.show(empty, true);
      D.setText(empty, state.error);
      body.innerHTML = "";
      return;
    }
    if (!state.items.length) {
      D.show(empty, true);
      D.setText(empty, "暂无 CRM 客户");
      body.innerHTML = "";
      return;
    }
    D.show(empty, false);
    body.innerHTML = state.items
      .map(function (c) {
        return (
          "<tr><td>" +
          D.escapeHtml(c.company_name || "-") +
          "</td><td>" +
          D.escapeHtml(c.country || "-") +
          "</td><td>" +
          D.escapeHtml(c.contact_name || "-") +
          "</td><td>" +
          D.escapeHtml(c.email || "-") +
          "</td><td>" +
          D.escapeHtml(c.phone || "-") +
          "</td><td>" +
          D.escapeHtml(c.owner_name || "未分配") +
          "</td><td>" +
          D.escapeHtml(c.stage || c.status || "-") +
          "</td></tr>"
        );
      })
      .join("");
  }

  async function load() {
    state.loading = true;
    state.error = "";
    render();
    try {
      var params = new URLSearchParams({ page: "1", page_size: "50" });
      if (state.keyword) params.set("keyword", state.keyword);
      var json = await requestJson("/api/crm/customers?" + params.toString());
      var data = json.data || {};
      state.items = data.items || [];
      state.total = data.total || state.items.length;
      state.loaded = true;
    } catch (e) {
      state.error = e.message || "加载失败";
      state.items = [];
    } finally {
      state.loading = false;
      render();
    }
  }

  function bind() {
    var btn = document.getElementById("crmSearchBtn");
    var input = document.getElementById("crmSearch");
    if (btn) {
      btn.onclick = function () {
        state.keyword = String((input && input.value) || "").trim();
        load();
      };
    }
    window.addEventListener("tradeos:workspace-tab", function (ev) {
      if (ev.detail && ev.detail.tab === "crm") load();
    });
    window.addEventListener("tradeos:crm-activate", function () {
      if (!state.loaded) load();
    });
  }

  function boot() {
    bind();
    if (new URLSearchParams(location.search).get("tab") === "crm") load();
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
