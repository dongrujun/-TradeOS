/**
 * 客户资产面板（原生，列表精简版）
 */
(function () {
  "use strict";

  var D = window.HxDom;
  var state = { loading: false, items: [], total: 0, keyword: "", error: "" };

  async function requestJson(url) {
    var response = await fetch(url);
    var data = await response.json();
    if (!response.ok || data.success === false) {
      throw new Error(data.detail || data.message || "请求失败");
    }
    return data;
  }

  function render() {
    D.setText(document.getElementById("custTotal"), String(state.total || state.items.length || 0));
    var empty = document.getElementById("custEmpty");
    var body = document.getElementById("custTableBody");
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
      D.setText(empty, "当前没有客户资产");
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
          D.escapeHtml(c.industry || "-") +
          "</td><td>" +
          D.escapeHtml(c.email || "-") +
          "</td><td>" +
          D.escapeHtml(c.phone || "-") +
          "</td><td>" +
          D.escapeHtml(c.owner_name || "待分配") +
          "</td><td>" +
          (c.website
            ? '<a href="' + D.escapeHtml(c.website) + '" target="_blank" rel="noopener">官网</a>'
            : "-") +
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
      var json = await requestJson("/api/customers/list?" + params.toString());
      var data = json.data || {};
      state.items = data.items || data.list || [];
      state.total = data.total || state.items.length;
    } catch (e) {
      // fallback CRM list
      try {
        var json2 = await requestJson("/api/crm/customers?page=1&page_size=50");
        var data2 = json2.data || {};
        state.items = data2.items || [];
        state.total = data2.total || state.items.length;
      } catch (e2) {
        state.error = e.message || "加载失败";
        state.items = [];
      }
    } finally {
      state.loading = false;
      render();
    }
  }

  function bind() {
    var btn = document.getElementById("custSearchBtn");
    var input = document.getElementById("custSearch");
    if (btn) {
      btn.onclick = function () {
        state.keyword = String((input && input.value) || "").trim();
        load();
      };
    }
    window.addEventListener("tradeos:workspace-tab", function (ev) {
      if (ev.detail && ev.detail.tab === "dashboard") load();
    });
  }

  function boot() {
    bind();
    if (new URLSearchParams(location.search).get("tab") === "dashboard") load();
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
