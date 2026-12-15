/**
 * 客户发现面板（原生）
 */
(function () {
  "use strict";

  var D = window.HxDom;
  var state = {
    chatInput: "",
    messages: [
      {
        role: "ai",
        content:
          "您好，我是 HX TradeOS 客户研究助手。请告诉我产品、目标国家和买家类型。默认找独立官网；「电商」开平台卖家；「海关」开美国、「墨西哥海关」开墨西哥（ImportYeti）；「多国海关」留给 Volza/Won.dev（先申请 Key）。"
      }
    ],
    logs: [],
    summary: { total: 0, queued: 0, running: 0, success: 0, failed: 0 },
    task: { id: null, status: "idle", phase: "等待任务", progress: 0, latestMessage: "" },
    pollTimer: null,
    reportedTaskIds: {}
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

  function renderMessages() {
    var box = document.getElementById("agentMessages");
    if (!box) return;
    box.innerHTML = state.messages
      .map(function (m) {
        var role = m.role === "user" ? "user" : "ai";
        var body = m.html
          ? String(m.html)
          : D.escapeHtml(m.content || "").replace(/\n/g, "<br>");
        return (
          '<div class="ws-chat__item' +
          (role === "user" ? " is-user" : "") +
          '"><div class="ws-chat__bubble">' +
          body +
          "</div></div>"
        );
      })
      .join("");
    box.scrollTop = box.scrollHeight;
  }

  function formatContactLeadLines(leads) {
    return (leads || [])
      .map(function (c, i) {
        var bits = [];
        bits.push(i + 1 + ". " + (c.title || c.domain || "未命名公司"));
        if (c.domain) bits.push("   官网：" + c.domain);
        if (c.contact_email) bits.push("   邮箱：" + c.contact_email);
        if (c.contact_phone) bits.push("   电话：" + c.contact_phone);
        if (c.contact_whatsapp) bits.push("   WhatsApp：" + c.contact_whatsapp);
        if (c.confidence_score != null) bits.push("   分数：" + c.confidence_score);
        return bits.join("\n");
      })
      .join("\n\n");
  }

  function buildContactLeadsHtml(leads, meta) {
    var head =
      "找到 <strong>" +
      D.escapeHtml(String((leads || []).length)) +
      "</strong> 家可联系客户" +
      (meta && meta.taskId ? "（任务 #" + D.escapeHtml(String(meta.taskId)) + "）" : "") +
      "：";
    if (!(leads || []).length) {
      return (
        head +
        '<div class="ws-chat__hint">本轮没有抽出邮箱/电话/WhatsApp 的线索。可换关键词再试，或查看结果页。</div>'
      );
    }
    var cards = (leads || [])
      .slice(0, 12)
      .map(function (c) {
        var lines = [];
        lines.push('<div class="ws-lead__name">' + D.escapeHtml(c.title || c.domain || "未命名") + "</div>");
        if (c.domain) {
          lines.push(
            '<div class="ws-lead__meta"><a href="' +
              D.escapeHtml(c.candidate_url || ("https://" + c.domain)) +
              '" target="_blank" rel="noopener">' +
              D.escapeHtml(c.domain) +
              "</a></div>"
          );
        }
        if (c.contact_email) {
          lines.push('<div class="ws-lead__contact">邮箱 ' + D.escapeHtml(c.contact_email) + "</div>");
        }
        if (c.contact_phone) {
          lines.push('<div class="ws-lead__contact">电话 ' + D.escapeHtml(c.contact_phone) + "</div>");
        }
        if (c.contact_whatsapp) {
          lines.push('<div class="ws-lead__contact">WhatsApp ' + D.escapeHtml(c.contact_whatsapp) + "</div>");
        }
        return '<div class="ws-lead">' + lines.join("") + "</div>";
      })
      .join("");
    return head + '<div class="ws-lead-list">' + cards + "</div>";
  }

  async function reportTaskContacts(taskId, taskPayload) {
    if (!taskId || state.reportedTaskIds[taskId]) return;
    state.reportedTaskIds[taskId] = true;
    var leads = (taskPayload && taskPayload.contact_leads) || [];
    if (!leads.length) {
      var companies = (taskPayload && taskPayload.recent_discovered_companies) || [];
      leads = companies.filter(function (c) {
        return c && (c.has_contact || c.contact_email || c.contact_phone || c.contact_whatsapp);
      });
    }
    var st = String((taskPayload && taskPayload.status) || state.task.status || "").toLowerCase();
    var failed = ["failed", "error"].indexOf(st) >= 0;
    if (failed) {
      state.messages.push({
        role: "ai",
        content: "任务失败：" + (taskPayload.latest_message || state.task.latestMessage || "请查看日志")
      });
      renderMessages();
      return;
    }
    var html = buildContactLeadsHtml(leads, { taskId: taskId });
    state.messages.push({ role: "ai", html: html, content: formatContactLeadLines(leads) });
    renderMessages();
    if (leads.length) {
      addLog("> 📇 可联系客户 " + leads.length + " 家");
      leads.slice(0, 8).forEach(function (c) {
        addLog(
          ">   " +
            (c.domain || c.title || "?") +
            " | " +
            (c.contact_email || "-") +
            " | " +
            (c.contact_phone || c.contact_whatsapp || "-")
        );
      });
    } else {
      addLog("> ⚠️ 本轮无可用联系方式线索");
    }
    fetchWallet();
  }

  function renderLogs() {
    var box = document.getElementById("agentLogs");
    if (!box) return;
    if (!state.logs.length && state.task.status === "idle") {
      box.innerHTML = '<div class="ws-terminal__empty">等待指令…</div>';
      return;
    }
    box.innerHTML = state.logs
      .map(function (line) {
        return '<div class="terminal-log">' + D.escapeHtml(line) + "</div>";
      })
      .join("");
    box.scrollTop = box.scrollHeight;
  }

  function renderSummary() {
    var s = state.summary;
    D.setText(document.getElementById("sumTotal"), String(s.total || 0));
    D.setText(document.getElementById("sumQueued"), String(s.queued || 0));
    D.setText(document.getElementById("sumRunning"), String(s.running || 0));
    D.setText(document.getElementById("sumSuccess"), String(s.success || 0));
    D.setText(document.getElementById("sumFailed"), String(s.failed || 0));
    D.setText(document.getElementById("agentTaskStatus"), state.task.status || "idle");
    D.setText(document.getElementById("agentTaskPhase"), state.task.phase || "-");
    D.setText(document.getElementById("agentTaskMsg"), state.task.latestMessage || "");
  }

  function applyWallet(w) {
    var el = document.getElementById("sumWallet");
    if (!el) return;
    if (w.wallet_unreachable) {
      el.textContent = "不可达";
      el.title = String(w.price_error || "无法读取 AI 余额");
      return;
    }
    if (w.available_minor == null) {
      el.textContent = "—";
      return;
    }
    el.textContent = (Number(w.available_minor) / 100).toFixed(2) + " 元";
    var tip = [];
    if (w.per_call_yuan != null) tip.push("约 " + Number(w.per_call_yuan).toFixed(2) + " 元/页");
    if (w.billing_ready) tip.push("计费就绪");
    else tip.push("计费未就绪");
    if (w.enterprise_snapshot && w.enterprise_snapshot.table) {
      tip.push("已同步 " + w.enterprise_snapshot.table);
    }
    el.title = tip.join(" · ");
  }

  async function fetchWallet(retry) {
    try {
      var json = await requestJson("/api/discovery/wallet");
      applyWallet((json && json.data) || {});
    } catch (e) {
      if (!retry) {
        setTimeout(function () {
          fetchWallet(true);
        }, 1200);
        return;
      }
      var el2 = document.getElementById("sumWallet");
      if (el2) el2.textContent = "—";
    }
  }

  function addLog(line) {
    state.logs.push(line);
    if (state.logs.length > 400) state.logs = state.logs.slice(-400);
    renderLogs();
  }

  async function fetchSummary() {
    try {
      var json = await requestJson("/api/agent/tasks/summary");
      var data = (json && json.data) || json || {};
      state.summary = {
        total: Number(data.total || 0),
        queued: Number(data.queued || 0),
        running: Number(data.running || 0),
        success: Number(data.success || data.completed || 0),
        failed: Number(data.failed || data.error || 0)
      };
      renderSummary();
    } catch (e) {
      /* ignore */
    }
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
        state.task.latestMessage = task.latest_message || state.task.latestMessage;
        if (task.latest_message) addLog("> " + task.latest_message);
        if (task.contact_lead_count != null) {
          state.task.latestMessage =
            (state.task.latestMessage || "") +
            (String(state.task.latestMessage || "").indexOf("可联系") >= 0
              ? ""
              : " · 可联系 " + task.contact_lead_count + " 家");
        }
        renderSummary();
        await fetchSummary();
        var st = String(state.task.status || "").toLowerCase();
        if (["success", "completed", "finished", "failed", "error"].indexOf(st) >= 0) {
          stopPoll();
          await reportTaskContacts(taskId, task);
        }
      } catch (e) {
        /* keep polling */
      }
    }, 3000);
  }

  async function sendCommand() {
    var input = document.getElementById("agentInput");
    var text = String((input && input.value) || "").trim();
    if (!text) return;
    state.messages.push({ role: "user", content: text });
    input.value = "";
    renderMessages();
    state.logs = [];
    state.task = {
      id: null,
      status: "running",
      phase: "submitting",
      progress: 0,
      latestMessage: "正在提交指令"
    };
    addLog("> 🚀 任务引擎启动：" + text);
    renderSummary();
    try {
      var json = await requestJson("/api/agent/command", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: text })
      });
      var data = (json && json.data) || {};
      if (data.message) addLog("> 📌 " + data.message);
      var exec = data.execution_result || {};
      var taskId = exec.task_id || null;
      state.task.id = taskId;
      state.task.status = exec.status || "queued";
      state.task.phase = exec.current_step || "queued";
      state.task.progress = Number(exec.progress_percent || 0);
      state.task.latestMessage = exec.latest_message || "任务已提交";
      addLog("> ✅ 任务创建：" + (taskId || "N/A"));
      state.messages.push({
        role: "ai",
        content: state.task.latestMessage || "任务已提交，可在右侧查看执行日志。"
      });
      renderMessages();
      renderSummary();
      await fetchSummary();
      if (taskId) startPoll(taskId);
    } catch (error) {
      state.task.status = "failed";
      state.task.latestMessage = error.message || "提交失败";
      addLog("> ❌ " + state.task.latestMessage);
      state.messages.push({ role: "ai", content: "提交失败：" + state.task.latestMessage });
      renderMessages();
      renderSummary();
    }
  }

  function bind() {
    var sendBtn = document.getElementById("agentSend");
    var input = document.getElementById("agentInput");
    if (sendBtn) sendBtn.onclick = sendCommand;
    if (input) {
      input.addEventListener("keydown", function (e) {
        if (e.key === "Enter" && !e.shiftKey) {
          e.preventDefault();
          sendCommand();
        }
      });
    }
    var refresh = document.getElementById("agentRefresh");
    if (refresh) {
      refresh.onclick = function () {
        fetchSummary();
        fetchWallet();
      };
    }
  }

  function boot() {
    bind();
    renderMessages();
    renderLogs();
    renderSummary();
    fetchSummary();
    fetchWallet();
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
