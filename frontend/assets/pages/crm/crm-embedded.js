(function () {
  let initialized = false;

  function initializeCRMWorkspace() {
    if (initialized) return;
    const root = document.getElementById("crmWorkspacePanel");
    if (!root) return;
    initialized = true;

  const state = {
    page: 1,
    pageSize: 500,
    total: 0,
    totalPages: 0,
    items: [],
    selectedCustomerId: null,
    selectedCustomer: null,
    users: [],
    currentQuickFilter: "all"
  };

  const $ = (id) => document.getElementById(id);

  function getValue(id) {
    const el = $(id);
    return el ? String(el.value ?? "") : "";
  }

  function setValue(id, value) {
    const el = $(id);
    if (el) el.value = value;
  }

  function bind(id, eventName, handler) {
    const el = $(id);
    if (el) el.addEventListener(eventName, handler);
  }

  function readCurrentUser() {
    try {
      const raw = localStorage.getItem("tradeos_session_v1");
      if (!raw) return null;
      const session = JSON.parse(raw);
      return session?.currentUser || null;
    } catch (error) {
      return null;
    }
  }

  function escapeHtml(value) {
    return String(value ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;")
      .replaceAll("'", "&#039;");
  }

  function formatNumber(value) {
    return Number(value || 0).toLocaleString("zh-CN");
  }

  function formatTime(value) {
    if (!value) return "-";
    return String(value).replace("T", " ").slice(0, 19);
  }

  function textOrDash(value) {
    const text = String(value ?? "").trim();
    return text || "-";
  }

  async function requestJson(url, options = {}) {
    const res = await fetch(url, options);
    const data = await res.json().catch(() => null);

    if (!res.ok || data?.success === false) {
      throw new Error(data?.message || data?.detail || `请求失败：${res.status}`);
    }

    return data;
  }

  function buildQuery() {
    const params = new URLSearchParams();

    params.set("page", String(state.page));
    params.set("page_size", String(state.pageSize));

    const keyword = getValue("keywordInput").trim();
    const scope = getValue("scopeSelect");
    const phoneStatus = getValue("phoneStatusSelect");
    const wechatStatus = getValue("wechatStatusSelect");
    const emailOpenStatus = getValue("emailOpenSelect");
    const hasEmail = getValue("emailSelect");
    const hasPhone = getValue("phoneSelect");
    const dateFrom = getValue("dateFromInput");
    const dateTo = getValue("dateToInput");
    const currentUser = readCurrentUser();

    if (keyword) params.set("keyword", keyword);

    if (scope) {
      params.set("scope", scope);
      if (scope === "mine" && currentUser?.id) {
        params.set("viewer_user_id", currentUser.id);
      }
    }

    if (phoneStatus) params.set("phone_status", phoneStatus);
    if (wechatStatus) params.set("wechat_status", wechatStatus);
    if (emailOpenStatus) params.set("email_open_status", emailOpenStatus);
    if (hasEmail) params.set("has_email", hasEmail);
    if (hasPhone) params.set("has_phone", hasPhone);
    if (dateFrom) params.set("date_from", dateFrom);
    if (dateTo) params.set("date_to", dateTo);

    return params.toString();
  }

  async function loadStats() {
    const json = await requestJson("/api/crm/customers/stats");
    const data = json.data || {};

    $("statTotal").textContent = formatNumber(data.total_customers);
    $("statToday").textContent = formatNumber(data.today_new_count);
    $("statWeek").textContent = formatNumber(data.week_new_count);
    $("statEmail").textContent = formatNumber(data.has_email_count);
    $("statPhone").textContent = formatNumber(data.has_phone_count);
  }

  async function loadUsers() {
    try {
      const json = await requestJson("/api/team/performance");
      const users = json?.data?.users || [];

      state.users = users.filter((u) => {
        return String(u.status || "active") === "active" && String(u.role || "") !== "admin";
      });

      renderOwnerOptions();
    } catch (error) {
      console.warn("load users failed:", error);
    }
  }

  function renderOwnerOptions() {
    const select = $("ownerSelect");
    if (!select) return;

    select.innerHTML = `<option value="">选择业务员</option>` + state.users.map((u) => {
      const name = u.user_name || u.username || `用户${u.user_id}`;
      return `<option value="${escapeHtml(u.user_id)}">${escapeHtml(name)}</option>`;
    }).join("");
  }

  async function loadCustomers() {
    const tbody = $("customerTbody");
    tbody.innerHTML = `<tr><td colspan="9" class="empty">加载中...</td></tr>`;

    const json = await requestJson(`/api/crm/customers?${buildQuery()}`);
    const data = json.data || {};

    state.items = Array.isArray(data.items) ? data.items : [];
    state.total = Number(data.total || 0);
    state.totalPages = Number(data.total_pages || 0);
    state.page = Number(data.page || state.page);

    renderTable();
    renderPager();
  }

  function renderPager() {
    $("summaryText").textContent =
      `共 ${formatNumber(state.total)} 个客户，当前第 ${formatNumber(state.page)} / ${formatNumber(state.totalPages || 1)} 页，每页 ${formatNumber(state.pageSize)} 条`;

    $("pageText").textContent = `${state.page} / ${state.totalPages || 1}`;
    $("prevBtn").disabled = state.page <= 1;
    $("nextBtn").disabled = state.totalPages > 0 && state.page >= state.totalPages;
  }

  function renderTable() {
    const tbody = $("customerTbody");

    if (!state.items.length) {
      tbody.innerHTML = `<tr><td colspan="9" class="empty">暂无客户</td></tr>`;
      return;
    }

    tbody.innerHTML = state.items.map((item) => {
      const website = item.website
        ? `<a class="website-link line-clamp" href="${escapeHtml(item.website)}" target="_blank">${escapeHtml(item.website)}</a>`
        : `<span class="muted">-</span>`;

      const email = item.email || "-";
      const phone = item.phone || "-";
      const industry = item.industry || "-";
      const country = item.country || "未知地区";

      const phoneClass = Number(item.phone_count || 0) > 0 ? "good" : "";
      const wechatClass = Number(item.wechat_count || 0) > 0 ? "good" : "";
      const emailOpenClass = Number(item.email_open_count || 0) > 0 ? "warn" : "";

      return `
        <tr>
          <td class="cell-id">${escapeHtml(item.id)}</td>

          <td>
            <div class="company-name line-clamp" data-open-id="${escapeHtml(item.id)}">${escapeHtml(item.company_name || "-")}</div>
            <div class="sub-line">${escapeHtml(country)}</div>
          </td>

          <td>${website}</td>

          <td>
            <div class="contact-line">
              <span>邮箱</span>
              <strong class="${email === "-" ? "muted" : ""}">${escapeHtml(email)}</strong>
            </div>
            <div class="contact-line">
              <span>电话</span>
              <strong class="${phone === "-" ? "muted" : ""}">${escapeHtml(phone)}</strong>
            </div>
          </td>

          <td>
            <div class="business-title line-clamp">${escapeHtml(industry)}</div>
            <div class="sub-line">${escapeHtml(item.status || "未标记状态")}</div>
          </td>

          <td>
            ${item.owner_name ? `<span class="badge">${escapeHtml(item.owner_name)}</span>` : `<span class="muted">未分配</span>`}
            ${item.last_action_user_name ? `<div class="sub-line">最近：${escapeHtml(item.last_action_user_name)}</div>` : ""}
          </td>

          <td>
            <div class="status-pills">
              <span class="status-pill ${phoneClass}">电话 ${formatNumber(item.phone_count)}</span>
              <span class="status-pill ${wechatClass}">微信 ${formatNumber(item.wechat_count)}</span>
              <span class="status-pill ${emailOpenClass}">邮件打开 ${formatNumber(item.email_open_count)}</span>
            </div>
          </td>

          <td><span class="source-pill">${escapeHtml(item.source || "-")}</span></td>

          <td>${formatTime(item.created_at)}</td>
        </tr>
      `;
    }).join("");

    document.querySelectorAll("[data-open-id]").forEach((el) => {
      el.addEventListener("click", () => openDrawer(Number(el.dataset.openId)));
    });
  }

  async function refreshAll() {
    try {
      await Promise.all([loadStats(), loadCustomers()]);
    } catch (error) {
      $("customerTbody").innerHTML = `<tr><td colspan="9" class="empty">加载失败：${escapeHtml(error.message)}</td></tr>`;
    }
  }

  async function openDrawer(customerId) {
    state.selectedCustomerId = customerId;

    $("drawerMask").classList.remove("hidden");
    $("customerDrawer").classList.remove("hidden");
    $("drawerCompanyName").textContent = "加载中...";
    $("actionTimeline").innerHTML = `<div class="timeline-empty">加载中...</div>`;

    await loadCustomerDetail(customerId);
  }

  function closeDrawer() {
    state.selectedCustomerId = null;
    state.selectedCustomer = null;
    $("drawerMask").classList.add("hidden");
    $("customerDrawer").classList.add("hidden");
  }

  async function loadCustomerDetail(customerId) {
    const json = await requestJson(`/api/crm/customers/${customerId}`);
    const data = json.data || {};
    const customer = data.customer || {};
    const logs = Array.isArray(data.action_logs) ? data.action_logs : [];

    state.selectedCustomer = customer;

    const aiSummary =
      customer.ai_summary ||
      customer.summary ||
      customer.profile_summary ||
      customer.sales_note ||
      `该客户来自 ${customer.source || "客户池"}，行业方向为 ${customer.industry || "暂未识别"}，官网为 ${customer.website || "暂未记录"}。`;

    const companyIntro =
      customer.company_intro ||
      customer.company_description ||
      customer.description ||
      customer.business_scope ||
      "暂无公司介绍，建议业务员先打开官网确认公司主营、出口能力和联系方式。";

    const products =
      customer.main_products ||
      customer.products ||
      customer.product_keywords ||
      customer.industry ||
      "暂无主营产品信息";

    const painPoints =
      customer.pain_points ||
      customer.business_opportunity ||
      customer.opportunity_summary ||
      "暂无机会点记录，可在电话沟通后补充业务员备注。";

    $("drawerCompanyName").textContent = customer.company_name || "-";
    $("drawerSubInfo").textContent = customer.website || "-";
    $("drawerAiSummary").textContent = textOrDash(aiSummary);
    $("drawerCompanyIntro").textContent = textOrDash(companyIntro);
    $("drawerIndustry").textContent = textOrDash(customer.industry);
    $("drawerProducts").textContent = textOrDash(products);
    $("drawerPainPoints").textContent = textOrDash(painPoints);
    $("drawerEmail").textContent = textOrDash(customer.email);
    $("drawerPhone").textContent = textOrDash(customer.phone);
    $("drawerContactName").textContent = textOrDash(customer.contact_name);
    $("drawerEmailOpen").textContent = customer.email_open_count
      ? `${formatNumber(customer.email_open_count)} 次，最近 ${formatTime(customer.last_email_opened_at)}`
      : "暂无打开记录";
    setValue("salesNoteInput", customer.sales_note || "");
    $("drawerOwnerText").textContent = `当前负责人：${customer.owner_name || "未分配"}`;

    $("openWebsiteBtn").href = customer.website || "#";
    $("openWebsiteBtn").style.pointerEvents = customer.website ? "auto" : "none";
    $("openWebsiteBtn").style.opacity = customer.website ? "1" : ".45";

    renderTimeline(logs);
  }

  function renderTimeline(logs) {
    if (!logs.length) {
      $("actionTimeline").innerHTML = `<div class="timeline-empty">暂无动作记录</div>`;
      return;
    }

    const labelMap = {
      phone_call: "电话记录",
      phone_called: "电话记录",
      wechat_added: "微信记录",
      wechat_chatted: "微信记录",
      customer_assigned: "客户分配",
      customer_released: "客户释放",
      customer_note: "客户备注",
      discovery_task_created: "找客户任务"
    };

    $("actionTimeline").innerHTML = logs.map((log) => {
      const label = labelMap[log.action_type] || log.action_type || "动作";
      return `
        <div class="timeline-item">
          <strong>${escapeHtml(label)} · ${escapeHtml(log.user_name || "未知用户")}</strong>
          <p>${escapeHtml(log.action_result || "")} ${escapeHtml(log.remark || "")}</p>
          <p>${formatTime(log.created_at)}</p>
        </div>
      `;
    }).join("");
  }

  async function markPhoneCall() {
    if (!state.selectedCustomerId) return;

    const remark = window.prompt("请输入电话记录备注", "已电话沟通");
    if (remark === null) return;

    await requestJson(`/api/customers/${state.selectedCustomerId}/actions/phone-call`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        result: "connected",
        remark: remark || "已电话沟通",
        duration_seconds: null,
        can_reassign: false
      })
    });

    await loadCustomerDetail(state.selectedCustomerId);
    await refreshAll();
  }

  async function markWechatAdded() {
    if (!state.selectedCustomerId) return;

    const remark = window.prompt("请输入微信记录备注", "已添加微信");
    if (remark === null) return;

    await requestJson(`/api/customers/${state.selectedCustomerId}/actions/wechat-add`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        result: "added",
        remark: remark || "已添加微信"
      })
    });

    await loadCustomerDetail(state.selectedCustomerId);
    await refreshAll();
  }

  async function saveSalesNote() {
    if (!state.selectedCustomerId) return;

    await requestJson(`/api/crm/customers/${state.selectedCustomerId}/remark`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        remark: getValue("salesNoteInput")
      })
    });

    await loadCustomerDetail(state.selectedCustomerId);
    await refreshAll();
    alert("备注已保存");
  }

  async function assignCustomer() {
    if (!state.selectedCustomerId) return;

    const toUserId = Number(getValue("ownerSelect") || 0);
    if (!toUserId) {
      alert("请选择业务员");
      return;
    }

    const user = state.users.find((u) => Number(u.user_id) === toUserId);
    const toUserName = user?.user_name || user?.username || "";

    await requestJson(`/api/customers/${state.selectedCustomerId}/actions/assign`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        to_user_id: toUserId,
        to_user_name: toUserName,
        assign_type: "assign",
        reason: "CRM客户池分配",
        remark: "CRM抽屉分配客户",
        sync_tasks: true
      })
    });

    await loadCustomerDetail(state.selectedCustomerId);
    await refreshAll();
  }

  async function releaseCustomer() {
    if (!state.selectedCustomerId) return;

    const ok = window.confirm("确认释放这个客户回公海吗？");
    if (!ok) return;

    await requestJson(`/api/customers/${state.selectedCustomerId}/actions/release`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        reason: "CRM客户池释放",
        remark: "CRM抽屉释放客户",
        sync_tasks: true
      })
    });

    await loadCustomerDetail(state.selectedCustomerId);
    await refreshAll();
  }

  function setQuickActive(filterKey) {
    state.currentQuickFilter = filterKey;

    document.querySelectorAll(".quick-filter").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.filter === filterKey);
    });
  }

  function resetAdvancedFilters() {
    setValue("scopeSelect", "");
    setValue("phoneStatusSelect", "");
    setValue("wechatStatusSelect", "");
    setValue("emailOpenSelect", "");
    setValue("emailSelect", "");
    setValue("phoneSelect", "");
    setValue("dateFromInput", "");
    setValue("dateToInput", "");
  }

  function applyQuickFilter(filterKey) {
    resetAdvancedFilters();
    setQuickActive(filterKey);

    if (filterKey === "mine") {
      setValue("scopeSelect", "mine");
    } else if (filterKey === "unassigned") {
      setValue("scopeSelect", "unassigned");
    } else if (filterKey === "called") {
      setValue("phoneStatusSelect", "called");
    } else if (filterKey === "not_called") {
      setValue("phoneStatusSelect", "not_called");
    } else if (filterKey === "wechat") {
      setValue("wechatStatusSelect", "added");
    } else if (filterKey === "email_opened") {
      setValue("emailOpenSelect", "opened");
    } else if (filterKey === "has_email") {
      setValue("emailSelect", "1");
    } else if (filterKey === "has_phone") {
      setValue("phoneSelect", "1");
    }

    state.page = 1;
    refreshAll();
  }

  document.querySelectorAll(".quick-filter").forEach((btn) => {
    btn.addEventListener("click", () => {
      applyQuickFilter(btn.dataset.filter || "all");
    });
  });

  bind("refreshBtn", "click", refreshAll);

  bind("searchBtn", "click", () => {
    state.page = 1;
    state.pageSize = Number(getValue("pageSizeSelect") || 500);
    refreshAll();
  });

  bind("resetBtn", "click", () => {
    setValue("keywordInput", "");
    setValue("pageSizeSelect", "500");
    resetAdvancedFilters();
    setQuickActive("all");
    state.page = 1;
    state.pageSize = 500;
    refreshAll();
  });

  bind("prevBtn", "click", () => {
    if (state.page > 1) {
      state.page -= 1;
      loadCustomers();
    }
  });

  bind("nextBtn", "click", () => {
    if (!state.totalPages || state.page < state.totalPages) {
      state.page += 1;
      loadCustomers();
    }
  });

  bind("keywordInput", "keydown", (event) => {
    if (event.key === "Enter") {
      state.page = 1;
      refreshAll();
    }
  });

  bind("closeDrawerBtn", "click", closeDrawer);
  bind("drawerMask", "click", closeDrawer);
  bind("callBtn", "click", markPhoneCall);
  bind("wechatBtn", "click", markWechatAdded);
  bind("saveNoteBtn", "click", saveSalesNote);
  bind("assignBtn", "click", assignCustomer);
  bind("releaseBtn", "click", releaseCustomer);

  loadUsers();
  refreshAll();

  }

  window.TradeOSCRM = window.TradeOSCRM || {};
  window.TradeOSCRM.init = initializeCRMWorkspace;

  window.addEventListener("tradeos:crm-activate", initializeCRMWorkspace);

  const startIfActive = () => {
    const tab = new URLSearchParams(window.location.search).get("tab");
    let authenticated = false;
    try {
      const session = JSON.parse(localStorage.getItem("tradeos_session_v1") || "null");
      authenticated = Boolean(session?.isAuthenticated && session?.currentUser);
    } catch (_) {
      authenticated = false;
    }
    if (tab === "crm" && authenticated) initializeCRMWorkspace();
  };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", startIfActive, { once: true });
  } else {
    startIfActive();
  }
})();
