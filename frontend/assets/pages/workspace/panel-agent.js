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
          "您好，我是 HX TradeOS 客户研究助手。请告诉我你销售的产品、目标国家和买家类型。"
      }
    ],
    logs: [],
    summary: { total: 0, queued: 0, running: 0, success: 0, failed: 0 },
    task: { id: null, status: "idle", phase: "等待任务", progress: 0, latestMessage: "" },
    pollTimer: null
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
        return (
          '<div class="agent-msg agent-msg--' +
          D.escapeHtml(m.role) +
          '"><div class="agent-msg__bubble">' +
          D.escapeHtml(m.content) +
          "</div></div>"
        );
      })
      .join("");
    box.scrollTop = box.scrollHeight;
  }

  function renderLogs() {
    var box = document.getElementById("agentLogs");
    if (!box) return;
    if (!state.logs.length && state.task.status === "idle") {
      box.innerHTML = '<div class="terminal-empty"><div class="terminal-empty__zzz">zZz</div><p>等待主人下发指令...</p></div>';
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
        renderSummary();
        await fetchSummary();
        var st = String(state.task.status || "").toLowerCase();
        if (["success", "completed", "finished", "failed", "error"].indexOf(st) >= 0) {
          stopPoll();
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
    if (refresh) refresh.onclick = fetchSummary;
  }

  function boot() {
    bind();
    renderMessages();
    renderLogs();
    renderSummary();
    fetchSummary();
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
