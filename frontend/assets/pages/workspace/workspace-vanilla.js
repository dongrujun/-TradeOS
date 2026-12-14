/**
 * 工作台原生控制器（匹配 index.html 的 ws-* 结构）
 */
(function () {
  "use strict";

  if (!window.HxSession || !HxSession.isLoggedIn()) {
    location.replace("./login.html?next=" + encodeURIComponent(location.pathname + location.search));
    return;
  }

  var D = window.HxDom;
  var TABS = ["agent", "dashboard", "crm", "brain"];
  var state = {
    activeTab: "agent",
    messages: [
      {
        role: "ai",
        content: "您好，我是 HX TradeOS 客户研究助手。请告诉我你销售的产品、目标国家和买家类型。"
      }
    ],
    logs: [],
    task: { id: null, status: "idle", phase: "-", progress: 0 },
    pollTimer: null,
    customers: [],
    crm: [],
    brain: {}
  };

  async function requestJson(url, options) {
    var response = await fetch(url, options || {});
    var text = await response.text();
    var data = null;
    try {
      data = text ? JSON.parse(text) : null;
    } catch (e) {
      throw new Error("接口返回不是合法 JSON");
    }
    if (!response.ok || (data && data.success === false)) {
      throw new Error((data && (data.detail || data.message)) || ("请求失败：" + response.status));
    }
    return data;
  }

  function tabFromUrl() {
    var t = new URLSearchParams(location.search).get("tab") || "agent";
    return TABS.indexOf(t) >= 0 ? t : "agent";
  }

  function setTab(tab) {
    if (TABS.indexOf(tab) < 0) tab = "agent";
    state.activeTab = tab;
    var url = new URL(location.href);
    url.searchParams.set("stage", "workspace");
    url.searchParams.set("tab", tab);
    history.replaceState({}, "", url.pathname + url.search);
    HxSession.saveUiState({ pageStage: "workspace", activeTab: tab });

    var titles = {
      agent: ["客户发现", "搜索、筛选并沉淀海外买家"],
      dashboard: ["客户资产中台", "按批次管理已沉淀客户资产"],
      crm: ["CRM 客户池", "分配客户、记录触达并推进跟进"],
      brain: ["企业大脑", "为客户发现与开发信提供统一知识基座"]
    };
    D.setText(document.getElementById("wsTitle"), titles[tab][0]);
    D.setText(document.getElementById("wsDesc"), titles[tab][1]);
    D.qsa("[data-ws-tab]").forEach(function (btn) {
      btn.classList.toggle("is-active", btn.getAttribute("data-ws-tab") === tab);
    });
    D.qsa("[data-ws-panel]").forEach(function (panel) {
      panel.hidden = panel.getAttribute("data-ws-panel") !== tab;
    });

    if (tab === "dashboard") loadCustomers();
    if (tab === "crm") loadCrm();
    if (tab === "brain") loadBrain();
  }

  function renderChat() {
    var box = document.getElementById("wsChatList");
    if (!box) return;
    box.innerHTML = state.messages
      .map(function (m) {
        return (
          '<div class="ws-chat__item is-' +
          D.escapeHtml(m.role) +
          '"><div class="ws-chat__bubble">' +
          D.escapeHtml(m.content) +
          "</div></div>"
        );
      })
      .join("");
    box.scrollTop = box.scrollHeight;
  }

  function renderLogs() {
    var box = document.getElementById("wsTaskLogs");
    if (!box) return;
    if (!state.logs.length) {
      box.innerHTML = '<div class="ws-terminal__empty">等待指令…</div>';
      return;
    }
    box.innerHTML = state.logs
      .map(function (line) {
        return "<div>" + D.escapeHtml(line) + "</div>";
      })
      .join("");
    box.scrollTop = box.scrollHeight;
  }

  function renderTaskMeta() {
    D.setText(document.getElementById("wsTaskStatus"), state.task.status || "idle");
    D.setText(document.getElementById("wsTaskPhase"), state.task.phase || "-");
    D.setText(document.getElementById("wsTaskProgress"), String(state.task.progress || 0) + "%");
  }

  function addLog(line) {
    state.logs.push(line);
    if (state.logs.length > 400) state.logs = state.logs.slice(-400);
    renderLogs();
  }

  function stopPoll() {
    if (state.pollTimer) {
      clearInterval(state.pollTimer);
      state.pollTimer = null;
    }
  }

  function startPoll(taskId) {
    stopPoll();
    state.pollTimer = setInterval(async function () {
      try {
        var json = await requestJson("/api/agent/tasks/" + taskId);
        var task = (json && json.data) || {};
        state.task.status = task.status || state.task.status;
        state.task.phase = task.current_step || task.phase || state.task.phase;
        state.task.progress = Number(task.progress_percent || task.progress || 0);
        if (task.latest_message) addLog("> " + task.latest_message);
        renderTaskMeta();
        var st = String(state.task.status || "").toLowerCase();
        if (["success", "completed", "finished", "failed", "error"].indexOf(st) >= 0) stopPoll();
      } catch (e) {
        /* ignore */
      }
    }, 3000);
  }

  async function sendCommand() {
    var input = document.getElementById("wsChatInput");
    var text = String((input && input.value) || "").trim();
    if (!text) return;
    state.messages.push({ role: "user", content: text });
    input.value = "";
    renderChat();
    state.logs = [];
    state.task = { id: null, status: "running", phase: "submitting", progress: 0 };
    addLog("> 🚀 " + text);
    renderTaskMeta();
    try {
      var json = await requestJson("/api/agent/command", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: text })
      });
      var data = (json && json.data) || {};
      if (data.message) addLog("> 📌 " + data.message);
      var exec = data.execution_result || {};
      state.task.id = exec.task_id || null;
      state.task.status = exec.status || "queued";
      state.task.phase = exec.current_step || "queued";
      state.task.progress = Number(exec.progress_percent || 0);
      addLog("> ✅ 任务 " + (state.task.id || "N/A"));
      state.messages.push({
        role: "ai",
        content: exec.latest_message || data.message || "任务已提交，请查看右侧日志。"
      });
      renderChat();
      renderTaskMeta();
      if (state.task.id) startPoll(state.task.id);
    } catch (error) {
      state.task.status = "failed";
      addLog("> ❌ " + (error.message || "提交失败"));
      state.messages.push({ role: "ai", content: "提交失败：" + (error.message || "") });
      renderChat();
      renderTaskMeta();
    }
  }

  function renderTable(bodyId, hintId, rows) {
    var body = document.getElementById(bodyId);
    var hint = document.getElementById(hintId);
    if (!body) return;
    D.setText(hint, "共 " + rows.length + " 条");
    if (!rows.length) {
      body.innerHTML = '<tr><td colspan="6">暂无数据</td></tr>';
      return;
    }
    body.innerHTML = rows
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
          (c.website
            ? '<a href="' + D.escapeHtml(c.website) + '" target="_blank" rel="noopener">打开</a>'
            : "-") +
          "</td></tr>"
        );
      })
      .join("");
  }

  async function loadCustomers() {
    D.setText(document.getElementById("wsCustomersHint"), "加载中…");
    try {
      var json = await requestJson("/api/customers/list?page=1&page_size=50");
      var data = json.data || {};
      state.customers = data.items || data.list || [];
      renderTable("wsCustomersBody", "wsCustomersHint", state.customers);
    } catch (e) {
      try {
        var json2 = await requestJson("/api/crm/customers?page=1&page_size=50");
        state.customers = (json2.data && json2.data.items) || [];
        renderTable("wsCustomersBody", "wsCustomersHint", state.customers);
      } catch (e2) {
        D.setText(document.getElementById("wsCustomersHint"), e.message || "加载失败");
      }
    }
  }

  async function loadCrm() {
    D.setText(document.getElementById("wsCrmHint"), "加载中…");
    try {
      var json = await requestJson("/api/crm/customers?page=1&page_size=50");
      state.crm = (json.data && json.data.items) || [];
      renderTable("wsCrmBody", "wsCrmHint", state.crm);
    } catch (e) {
      D.setText(document.getElementById("wsCrmHint"), e.message || "加载失败");
    }
  }

  function fillBrain(p) {
    p = p || {};
    var map = {
      brainCompanyName: p.company_name || "",
      brainBrandName: p.brand_name || "",
      brainWebsite: p.website || "",
      brainIntro: p.company_intro || p.intro || ""
    };
    Object.keys(map).forEach(function (id) {
      var el = document.getElementById(id);
      if (el) el.value = map[id];
    });
  }

  async function loadBrain() {
    D.setText(document.getElementById("wsBrainHint"), "读取中…");
    try {
      var json = await requestJson("/api/settings/business-profile");
      state.brain = json.data || {};
      fillBrain(state.brain);
      D.setText(document.getElementById("wsBrainHint"), "已加载");
    } catch (e) {
      D.setText(document.getElementById("wsBrainHint"), e.message || "读取失败");
    }
  }

  async function saveBrain() {
    var body = Object.assign({}, state.brain, {
      company_name: document.getElementById("brainCompanyName").value.trim(),
      brand_name: document.getElementById("brainBrandName").value.trim(),
      website: document.getElementById("brainWebsite").value.trim(),
      company_intro: document.getElementById("brainIntro").value.trim()
    });
    D.setText(document.getElementById("wsBrainHint"), "保存中…");
    try {
      var json = await requestJson("/api/settings/business-profile", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body)
      });
      state.brain = json.data || body;
      D.setText(document.getElementById("wsBrainHint"), "已保存");
    } catch (e) {
      try {
        var json2 = await requestJson("/api/settings/business-profile", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body)
        });
        state.brain = json2.data || body;
        D.setText(document.getElementById("wsBrainHint"), "已保存");
      } catch (e2) {
        D.setText(document.getElementById("wsBrainHint"), e2.message || e.message || "保存失败");
      }
    }
  }

  function bind() {
    var user = HxSession.getUser() || {};
    D.setText(document.getElementById("wsUserName"), user.display_name || user.username || "-");

    D.qsa("[data-ws-tab]").forEach(function (btn) {
      D.on(btn, "click", function () {
        setTab(btn.getAttribute("data-ws-tab"));
      });
    });
    D.on(document.getElementById("wsLogout"), "click", function () {
      HxSession.clear();
      location.href = "./login.html";
    });
    D.on(document.getElementById("wsSendBtn"), "click", sendCommand);
    D.on(document.getElementById("wsChatInput"), "keydown", function (e) {
      if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        sendCommand();
      }
    });
    D.on(document.getElementById("wsRefreshCustomers"), "click", loadCustomers);
    D.on(document.getElementById("wsRefreshCrm"), "click", loadCrm);
    D.on(document.getElementById("wsSaveBrain"), "click", saveBrain);

    window.addEventListener("tradeos:navigate-tab", function (event) {
      var tab = String((event.detail && event.detail.tab) || "");
      if (TABS.indexOf(tab) >= 0) setTab(tab);
    });
  }

  function boot() {
    bind();
    renderChat();
    renderLogs();
    renderTaskMeta();
    setTab(tabFromUrl());
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
