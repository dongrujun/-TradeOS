/**
 * ERP 客户页（原生 JS，无 Vue）
 * 只读：/api/integrations/erp/* → 本地缓存；不写 ERP。
 */
(function () {
  "use strict";

  var API_BASE = "/api/integrations/erp";
  var state = {
    statusLoading: false,
    status: {
      configured: false,
      api_base: "",
      company_code: "",
      user: "",
      customer_table: "rp_cusmas"
    },
    cachedTotal: 0,
    lastSyncedAt: null,
    syncing: false,
    keyword: "",
    loading: false,
    loadError: "",
    rows: [],
    total: 0,
    page: 1,
    pageSize: 50,
    searchTimer: 0
  };

  var el = {};

  function $(id) {
    return document.getElementById(id);
  }

  function escapeHtml(value) {
    return String(value == null ? "" : value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function formatDateTime(value) {
    if (!value) return "-";
    return String(value).replace("T", " ").slice(0, 16);
  }

  function usedLabel(row) {
    if (row.is_used === 1 || row.is_used === true) return "启用";
    if (row.is_used === 0 || row.is_used === false) return "停用";
    return "未知";
  }

  function usedClass(row) {
    if (row.is_used === 1 || row.is_used === true) return "erp-tag is-on";
    if (row.is_used === 0 || row.is_used === false) return "erp-tag is-off";
    return "erp-tag";
  }

  function totalPages() {
    return Math.max(1, Math.ceil(state.total / state.pageSize));
  }

  function pageStart() {
    return state.total === 0 ? 0 : (state.page - 1) * state.pageSize + 1;
  }

  function pageEnd() {
    return Math.min(state.total, state.page * state.pageSize);
  }

  function readSession() {
    try {
      var raw = localStorage.getItem("tradeos_session_v1");
      if (!raw) return null;
      var session = JSON.parse(raw);
      if (!session || !session.isAuthenticated || !session.currentUser) return null;
      return session;
    } catch (error) {
      return null;
    }
  }

  function authHeaders() {
    var session = readSession() || {};
    var headers = { Accept: "application/json" };
    if (session.authToken) {
      headers.Authorization = "Bearer " + session.authToken;
      headers["X-Team-Token"] = session.authToken;
    }
    return headers;
  }

  function ensureLoggedIn() {
    if (readSession()) return true;
    showNotice("warn", "未登录。正在跳转到登录页…");
    window.setTimeout(function () {
        window.location.replace("./login.html?next=" + encodeURIComponent("./erp-customers.html"));
      }, 600);
      return false;
    }

  function showNotice(type, text) {
    if (!el.notice) return;
    if (!text) {
      el.notice.hidden = true;
      el.notice.textContent = "";
      return;
    }
    el.notice.hidden = false;
    el.notice.className = "erp-notice is-" + type;
    el.notice.textContent = text;
  }

  function setLoadError(text) {
    if (!el.loadError) return;
    if (!text) {
      el.loadError.hidden = true;
      el.loadError.textContent = "";
      return;
    }
    el.loadError.hidden = false;
    el.loadError.textContent = text;
  }

  async function requestJson(url, options) {
    options = options || {};
    var headers = Object.assign({}, authHeaders(), options.headers || {});
    if (options.body && !headers["Content-Type"]) {
      headers["Content-Type"] = "application/json; charset=utf-8";
    }

    var response = await fetch(url, Object.assign({}, options, { headers: headers }));
    var text = await response.text();
    var data = null;
    try {
      data = text ? JSON.parse(text) : null;
    } catch (error) {
      throw new Error("接口返回不是合法 JSON：" + url);
    }

    if (response.status === 401) {
      showNotice("warn", "登录已失效，正在跳转到登录页…");
      window.setTimeout(function () {
        window.location.replace("./login.html?next=" + encodeURIComponent("./erp-customers.html"));
      }, 600);
      throw new Error((data && (data.detail || data.message)) || "请先登录后再查看 ERP 客户");
    }

    if (!response.ok) {
      throw new Error((data && (data.detail || data.message)) || ("请求失败：" + response.status));
    }
    return data;
  }

  function renderStatus() {
    var configured = !!state.status.configured;
    el.statusDot.textContent = configured ? "已配置" : "未配置";
    el.statusDot.className = "erp-status__dot" + (configured ? " is-ready" : "");
    if (configured) {
      el.statusDesc.textContent =
        "接口 " +
        (state.status.api_base || "-") +
        " · 企业 " +
        (state.status.company_code || "-") +
        " · 用户 " +
        (state.status.user || "-") +
        " · 客户表 " +
        (state.status.customer_table || "rp_cusmas");
    } else {
      el.statusDesc.textContent =
        "未检测到 ERP 会话凭证：请从 ERP「客户增长 → ERP客户」进入；" +
        "或在 backend/.env 配置 ERP_COMPANY_CODE / ERP_USERNAME / ERP_PASSWORD（运维兜底）。";
    }
    el.cachedTotal.textContent = String(state.cachedTotal || 0);
    el.cachedSub.textContent = "来自 " + (state.status.customer_table || "rp_cusmas");
    el.lastSync.textContent = formatDateTime(state.lastSyncedAt);
    el.btnRefreshStatus.textContent = state.statusLoading ? "读取中…" : "刷新状态";
    el.btnRefreshStatus.disabled = !!state.statusLoading;
    el.btnSync.disabled = !!state.syncing || !configured;
    el.btnSync.textContent = state.syncing ? "同步中…" : "从 ERP 同步客户";
  }

  function renderTable() {
    el.queryTotal.textContent = String(state.total || 0);
    el.querySub.textContent = state.keyword ? "关键字：" + state.keyword : "全部客户";
    el.pagerInfo.textContent =
      "共 " +
      state.total +
      " 条，当前显示 " +
      pageStart() +
      "-" +
      pageEnd() +
      "，第 " +
      state.page +
      " / " +
      totalPages() +
      " 页";
    el.btnPrev.disabled = state.page <= 1 || state.loading;
    el.btnNext.disabled = state.page >= totalPages() || state.loading;

    if (state.loading) {
      el.empty.hidden = false;
      el.tableWrap.hidden = true;
      el.emptyIcon.textContent = "⏳";
      el.emptyTitle.textContent = "正在读取 ERP 客户…";
      el.emptyDesc.textContent = "查询本地缓存表 erp_customer_cache。";
      return;
    }

    if (!state.rows.length) {
      el.empty.hidden = false;
      el.tableWrap.hidden = true;
      el.emptyIcon.textContent = "📦";
      el.emptyTitle.textContent = state.keyword ? "没有匹配的客户" : "还没有同步过 ERP 客户";
      el.emptyDesc.textContent = state.keyword
        ? "换个客户代码或名称再试。"
        : "点右上角「从 ERP 同步客户」，把 ERP 的客户主数据拉到本地缓存。";
      el.tableBody.innerHTML = "";
      return;
    }

    el.empty.hidden = true;
    el.tableWrap.hidden = false;
    el.tableBody.innerHTML = state.rows
      .map(function (row) {
        return (
          "<tr>" +
          '<td class="erp-table__code">' +
          escapeHtml(row.erp_cus_no) +
          "</td>" +
          '<td class="erp-table__name">' +
          escapeHtml(row.erp_cus_name || "-") +
          "</td>" +
          "<td>" +
          escapeHtml(row.short_name || "-") +
          "</td>" +
          "<td>" +
          escapeHtml(row.country || "-") +
          "</td>" +
          "<td>" +
          escapeHtml(row.contact_name || "-") +
          "</td>" +
          "<td><span class=\"erp-table__clip\" title=\"" +
          escapeHtml(row.phone || "") +
          '">' +
          escapeHtml(row.phone || "-") +
          "</span></td>" +
          "<td><span class=\"erp-table__clip\" title=\"" +
          escapeHtml(row.email || "") +
          '">' +
          escapeHtml(row.email || "-") +
          "</span></td>" +
          "<td><span class=\"erp-table__clip\" title=\"" +
          escapeHtml(row.address || "") +
          '">' +
          escapeHtml(row.address || "-") +
          "</span></td>" +
          "<td>" +
          escapeHtml(row.level || "-") +
          "</td>" +
          "<td>" +
          escapeHtml(row.saleman || "-") +
          "</td>" +
          "<td>" +
          escapeHtml(row.currency || "-") +
          "</td>" +
          "<td><span class=\"" +
          usedClass(row) +
          '">' +
          escapeHtml(usedLabel(row)) +
          "</span></td>" +
          "<td>" +
          escapeHtml(formatDateTime(row.synced_at)) +
          "</td>" +
          '<td><button type="button" class="erp-btn erp-btn--push" data-push-cus="' +
          escapeHtml(row.erp_cus_no || "") +
          '">确认回写</button></td>' +
          "</tr>"
        );
      })
      .join("");

    el.tableBody.querySelectorAll("[data-push-cus]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var cusNo = btn.getAttribute("data-push-cus") || "";
        var row = (state.rows || []).find(function (r) {
          return String(r.erp_cus_no || "") === cusNo;
        });
        if (row) pushCustomer(row);
      });
    });
  }

  async function pushCustomer(row) {
    if (!row || !row.erp_cus_no) return;
    var ok = window.confirm(
      "确认把缓存客户写回 ERP？\n\n代码：" +
        row.erp_cus_no +
        "\n名称：" +
        (row.erp_cus_name || "") +
        "\n\n仅在明确确认后才会调用 ERP /Public/save。"
    );
    if (!ok) return;
    try {
      var data = await requestJson(API_BASE + "/push-customer", {
        method: "POST",
        body: JSON.stringify({
          confirm: true,
          erp_cus_no: row.erp_cus_no,
          erp_cus_name: row.erp_cus_name || row.erp_cus_no,
          contact_name: row.contact_name || "",
          phone: row.phone || "",
          email: row.email || "",
          country: row.country || "",
          address: row.address || ""
        })
      });
      showNotice("success", (data && data.message) || "已提交回写 ERP，请在 ERP 侧核对。");
    } catch (error) {
      showNotice("error", "回写失败：" + error.message);
    }
  }

  async function fetchStatus() {
    state.statusLoading = true;
    renderStatus();
    try {
      var data = await requestJson(API_BASE + "/status");
      var payload = (data && data.data) || {};
      state.status = payload.config || state.status;
      state.cachedTotal = payload.cached_customers || 0;
      state.lastSyncedAt = payload.last_synced_at || null;
    } catch (error) {
      showNotice("error", "读取 ERP 配置失败：" + error.message);
    } finally {
      state.statusLoading = false;
      renderStatus();
    }
  }

  async function fetchCustomers(targetPage) {
    if (typeof targetPage === "number") state.page = targetPage;
    state.loading = true;
    state.loadError = "";
    setLoadError("");
    renderTable();
    try {
      var params = new URLSearchParams({
        keyword: state.keyword || "",
        page: String(state.page),
        page_size: String(state.pageSize)
      });
      var data = await requestJson(API_BASE + "/customers?" + params.toString());
      var payload = (data && data.data) || {};
      state.rows = payload.items || [];
      state.total = payload.total || 0;
      if (state.rows.length === 0 && state.total > 0 && state.page > 1) {
        state.page = Math.max(1, Math.ceil(state.total / state.pageSize));
        state.loading = false;
        return fetchCustomers();
      }
    } catch (error) {
      state.rows = [];
      state.total = 0;
      state.loadError =
        error.message === "请先登录后再查看 ERP 客户"
          ? "请先登录后再查看 ERP 客户。"
          : "读取 ERP 客户失败：" + error.message;
      setLoadError(state.loadError);
    } finally {
      state.loading = false;
      renderTable();
      renderStatus();
    }
  }

  async function syncCustomers() {
    if (state.syncing || !state.status.configured) return;
    state.syncing = true;
    showNotice("", "");
    renderStatus();
    try {
      var data = await requestJson(API_BASE + "/sync-customers", {
        method: "POST",
        body: JSON.stringify({ page_size: 500, max_pages: 20 })
      });
      var result = (data && data.data) || {};
      showNotice(
        "success",
        "同步完成：ERP 返回 " +
          (result.fetched || 0) +
          " 条，新增 " +
          (result.inserted || 0) +
          " 条，更新 " +
          (result.updated || 0) +
          " 条" +
          (result.skipped ? "，跳过 " + result.skipped + " 条（缺客户代码）" : "") +
          "。ERP 里的数据没有被改动。"
      );
      state.page = 1;
      await fetchStatus();
      await fetchCustomers();
    } catch (error) {
      showNotice("error", "同步失败：" + error.message);
    } finally {
      state.syncing = false;
      renderStatus();
    }
  }

  function bind() {
    el = {
      statusDot: $("erpStatusDot"),
      statusDesc: $("erpStatusDesc"),
      btnRefreshStatus: $("erpBtnRefreshStatus"),
      btnSync: $("erpBtnSync"),
      notice: $("erpNotice"),
      cachedTotal: $("erpCachedTotal"),
      cachedSub: $("erpCachedSub"),
      lastSync: $("erpLastSync"),
      queryTotal: $("erpQueryTotal"),
      querySub: $("erpQuerySub"),
      keyword: $("erpKeyword"),
      btnSearch: $("erpBtnSearch"),
      btnReset: $("erpBtnReset"),
      loadError: $("erpLoadError"),
      empty: $("erpEmpty"),
      emptyIcon: $("erpEmptyIcon"),
      emptyTitle: $("erpEmptyTitle"),
      emptyDesc: $("erpEmptyDesc"),
      tableWrap: $("erpTableWrap"),
      tableBody: $("erpTableBody"),
      pagerInfo: $("erpPagerInfo"),
      btnPrev: $("erpBtnPrev"),
      btnNext: $("erpBtnNext")
    };

    el.btnRefreshStatus.addEventListener("click", function () {
      fetchStatus();
    });
    el.btnSync.addEventListener("click", function () {
      syncCustomers();
    });
    el.btnSearch.addEventListener("click", function () {
      state.keyword = el.keyword.value.trim();
      fetchCustomers(1);
    });
    el.btnReset.addEventListener("click", function () {
      window.clearTimeout(state.searchTimer);
      el.keyword.value = "";
      state.keyword = "";
      fetchCustomers(1);
    });
    el.keyword.addEventListener("input", function () {
      window.clearTimeout(state.searchTimer);
      state.searchTimer = window.setTimeout(function () {
        state.keyword = el.keyword.value.trim();
        fetchCustomers(1);
      }, 320);
    });
    el.keyword.addEventListener("keydown", function (event) {
      if (event.key === "Enter") {
        window.clearTimeout(state.searchTimer);
        state.keyword = el.keyword.value.trim();
        fetchCustomers(1);
      }
    });
    el.btnPrev.addEventListener("click", function () {
      if (state.page > 1) fetchCustomers(state.page - 1);
    });
    el.btnNext.addEventListener("click", function () {
      if (state.page < totalPages()) fetchCustomers(state.page + 1);
    });
  }

  function boot() {
    bind();
    if (!ensureLoggedIn()) return;
    renderStatus();
    renderTable();
    fetchStatus();
    fetchCustomers();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})();
