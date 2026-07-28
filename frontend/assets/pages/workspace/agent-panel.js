/**
 * [FILE ROLE NOTE] AI 工作台脚本
 * 功能: 负责工作台聊天窗口、指令提交、任务日志、状态持久化。跳页返回后仍显示指令状态通常靠它。
 * 调用方: 首页工作台
 * 依赖: 调用 agent 接口与 store
 * 删除建议: 不建议删；AI 工作台会挂
 */
window.TradeOSApp = window.TradeOSApp || {};

window.TradeOSApp.createAgentPanelModule = function createAgentPanelModule(ctx) {
  let elapsedTimer = null;
  let taskPollTimer = null;
  let summaryPollTimer = null;
  let persistTimer = null;
  let discoveredCompanyKeys = new Set();

  const restored = window.TradeOSApp.restoreAgentState();

  const state = Vue.reactive({
    chatInput: restored.chatInput || "",
    chatMessages:
      Array.isArray(restored.chatMessages) && restored.chatMessages.length
        ? restored.chatMessages
        : window.TradeOSApp.createDefaultAgentState().chatMessages,
    taskLogs: Array.isArray(restored.taskLogs) ? restored.taskLogs : [],
    taskSummary: {
      total: Number(restored.taskSummary?.total || 0),
      queued: Number(restored.taskSummary?.queued || 0),
      running: Number(restored.taskSummary?.running || 0),
      success: Number(restored.taskSummary?.success || 0),
      failed: Number(restored.taskSummary?.failed || 0)
    },
    currentTask: {
      id: restored.currentTask?.id ?? null,
      progress: Number(restored.currentTask?.progress || 0),
      status: restored.currentTask?.status || "idle",
      phase: restored.currentTask?.phase || "等待任务",
      latestMessage: restored.currentTask?.latestMessage || "",
      startedAt: restored.currentTask?.startedAt || null,
      elapsedSeconds: Number(restored.currentTask?.elapsedSeconds || 0)
    }
  });

  const BLOCKING_TASK_STATUSES = ["running", "queued", "processing", "submitted"];
  const FINAL_TASK_STATUSES = ["success", "completed", "finished", "failed", "error"];

  const isBlockingTaskStatus = (status) => {
    return BLOCKING_TASK_STATUSES.includes(String(status || "").toLowerCase());
  };

  const isFinalTaskStatus = (status) => {
    return FINAL_TASK_STATUSES.includes(String(status || "").toLowerCase());
  };

  const resetCurrentTaskToIdle = (message = "") => {
    state.currentTask.id = null;
    state.currentTask.progress = 0;
    state.currentTask.status = "idle";
    state.currentTask.phase = "等待任务";
    state.currentTask.latestMessage = message || "";
    state.currentTask.startedAt = null;
    state.currentTask.elapsedSeconds = 0;
    resetElapsedTimer();
    stopTaskPolling();
    schedulePersist();
  };

  const isBackendTaskStale = (task) => {
    const status = String(task?.status || "").toLowerCase();
    if (!["running", "queued", "processing", "submitted"].includes(status)) {
      return false;
    }

    const rawUpdatedAt = task?.updated_at || task?.updatedAt || task?.created_at || "";
    if (!rawUpdatedAt) return false;

    const updatedTime = new Date(rawUpdatedAt).getTime();
    if (!updatedTime || Number.isNaN(updatedTime)) return false;

    // 后端 12 分钟没有更新，就认为任务已经卡住
    return Date.now() - updatedTime > 12 * 60 * 1000;
  };

  const isCurrentTaskStale = () => {
    if (!isBlockingTaskStatus(state.currentTask.status)) return false;
    const startedAt = Number(state.currentTask.startedAt || 0);
    if (!startedAt) return false;
    return Date.now() - startedAt > 15 * 60 * 1000;
  };

  const persistState = () => {
    window.TradeOSApp.saveAgentState(state);
  };

  const schedulePersist = () => {
    if (persistTimer) {
      clearTimeout(persistTimer);
    }
    persistTimer = setTimeout(() => {
      persistState();
      persistTimer = null;
    }, 120);
  };

  const scrollChatToBottom = async () => {
    await Vue.nextTick();
    const chatContainer = document.getElementById("chat-container");
    if (chatContainer) {
      chatContainer.scrollTop = chatContainer.scrollHeight;
    }
  };

  const scrollLogToBottom = async () => {
    await Vue.nextTick();
    const logs = document.getElementById("log-terminal");
    if (logs) {
      logs.scrollTop = logs.scrollHeight;
    }
  };

  const addLog = async (text) => {
    const now = new Date();
    state.taskLogs.push({
      time: now.toTimeString().split(" ")[0],
      text
    });
    if (state.taskLogs.length > 300) {
      state.taskLogs = state.taskLogs.slice(-300);
    }
    schedulePersist();
    await scrollLogToBottom();
  };

  const resetElapsedTimer = () => {
    if (elapsedTimer) {
      clearInterval(elapsedTimer);
      elapsedTimer = null;
    }
  };

  const startElapsedTimer = (keepStartedAt = false) => {
    resetElapsedTimer();

    if (!keepStartedAt || !state.currentTask.startedAt) {
      state.currentTask.startedAt = Date.now();
    }

    state.currentTask.elapsedSeconds = Math.floor(
      (Date.now() - Number(state.currentTask.startedAt || Date.now())) / 1000
    );

    elapsedTimer = setInterval(() => {
      if (!state.currentTask.startedAt) return;
      state.currentTask.elapsedSeconds = Math.floor(
        (Date.now() - Number(state.currentTask.startedAt)) / 1000
      );
      schedulePersist();
    }, 1000);
  };

  const stopTaskPolling = () => {
    if (taskPollTimer) {
      clearInterval(taskPollTimer);
      taskPollTimer = null;
    }
  };

  const startTaskPolling = (taskId) => {
    stopTaskPolling();

    taskPollTimer = setInterval(async () => {
      try {
        await fetchTaskDetail(taskId, false);
      } catch (error) {
        console.error("轮询任务详情失败：", error);
      }
    }, 2000);
  };

  const stopSummaryPolling = () => {
    if (summaryPollTimer) {
      clearInterval(summaryPollTimer);
      summaryPollTimer = null;
    }
  };

  const startSummaryPolling = () => {
    stopSummaryPolling();

    summaryPollTimer = setInterval(async () => {
      try {
        await fetchTaskSummary(false);
      } catch (error) {
        console.error("轮询任务统计失败：", error);
      }
    }, 5000);
  };

  const requestJson = async (url, options = {}) => {
    const response = await fetch(url, options);
    const text = await response.text();

    let data = null;
    try {
      data = text ? JSON.parse(text) : null;
    } catch (error) {
      throw new Error(text || "接口返回不是合法 JSON");
    }

    if (!response.ok) {
      throw new Error(
        data?.detail ||
          data?.message ||
          `请求失败：${response.status} ${response.statusText}`
      );
    }

    return data;
  };

  const fetchTaskSummary = async (log = false) => {
    const json = await requestJson("/api/agent/tasks/summary");
    const data = json?.data || {};

    state.taskSummary.total = data.total || 0;
    state.taskSummary.queued = data.queued || 0;
    state.taskSummary.running = data.running || 0;
    state.taskSummary.success = data.success || 0;
    state.taskSummary.failed = data.failed || 0;
    schedulePersist();

    if (log) {
      await addLog(
        `> 📊 当前任务统计：总数 ${state.taskSummary.total} / 执行中 ${state.taskSummary.running} / 已完成 ${state.taskSummary.success}`
      );
    }
  };

  const applyTaskDetailToState = async (task) => {
    if (!task) return;

    if (isBackendTaskStale(task)) {
      await addLog(`> 🧹 任务 ${task.id} 后端长时间无更新，已自动解除前端锁定`);
      resetCurrentTaskToIdle("任务长时间无更新，已解除锁定");
      return;
    }

    state.currentTask.id = task.id || null;
    state.currentTask.status = task.status || "idle";
    state.currentTask.phase = task.current_step || "未知阶段";
    state.currentTask.progress = Number(task.progress_percent || 0);
    state.currentTask.latestMessage = task.latest_message || "";
    schedulePersist();

    if (Array.isArray(task.recent_discovered_companies) && task.recent_discovered_companies.length > 0) {
      const freshRows = [...task.recent_discovered_companies]
        .reverse()
        .filter((item) => {
          const key = `${item.id || ""}-${item.domain || ""}-${item.candidate_url || ""}`;
          if (!key || discoveredCompanyKeys.has(key)) return false;
          discoveredCompanyKeys.add(key);
          return true;
        });

      for (const item of freshRows) {
        const companyName = item.title || item.domain || "未命名站点";
        const siteUrl = item.candidate_url || "";
        const selectedMark = Number(item.is_selected || 0) === 1 ? "✅ 已入候选池" : "🔎 命中官网";
        await addLog(`> ${selectedMark}：${companyName}`);
        if (siteUrl) {
          await addLog(`> 🌐 官网：${siteUrl}`);
        }
        if (item.domain) {
          await addLog(`> 🏷️ 域名：${item.domain}`);
        }
      }
    }

    if (state.currentTask.status === "success" || state.currentTask.status === "completed") {
      state.currentTask.progress = 100;
      stopTaskPolling();
      resetElapsedTimer();

      await addLog(
        `> ✅ 任务 ${task.id} 已完成：发现 ${task.total_found || 0} / 解析 ${task.total_parsed || 0} / 入库 ${task.total_built || 0}`
      );

      if (ctx && typeof ctx.fetchCustomers === "function") {
        try {
          await ctx.fetchCustomers();
          await addLog("> 🔄 客户池已自动刷新");
        } catch (error) {
          await addLog(`> ⚠️ 客户池刷新失败：${error?.message || "未知错误"}`);
        }
      }

      resetCurrentTaskToIdle("任务已完成，可以继续下发新指令");
    }

    if (state.currentTask.status === "failed") {
      stopTaskPolling();
      resetElapsedTimer();
      state.currentTask.progress = 100;
      await addLog(`> ❌ 任务 ${task.id} 执行失败：${task.error_message || "未知错误"}`);
      resetCurrentTaskToIdle("任务失败，可以重新下发新指令");
    }

    schedulePersist();
  };

  const fetchTaskDetail = async (taskId, log = true) => {
    const json = await requestJson(`/api/agent/tasks/${taskId}`);
    const task = json?.data || null;

    if (log && task) {
      await addLog(
        `> 📍 Task ${task.id}：${task.current_step || "unknown"} / ${task.progress_percent || 0}% / ${task.latest_message || "无说明"}`
      );
    }

    await applyTaskDetailToState(task);
    return task;
  };

  const formatParsedCommand = async (parsed) => {
    if (!parsed) return;

    await addLog("> 🧠 AI 指令解析完成");

    if (parsed.parse_mode) {
      await addLog(`> 🧩 解析模式：${parsed.parse_mode}`);
    }
    if (parsed.city) {
      await addLog(`> 📍 城市识别：${parsed.city}`);
    }
    if (parsed.district) {
      await addLog(`> 📍 区县识别：${parsed.district}`);
    }
    if (parsed.province) {
      await addLog(`> 📍 省份识别：${parsed.province}`);
    }
    if (parsed.country) {
      await addLog(`> 🌍 国家识别：${parsed.country}`);
    }
    if (Array.isArray(parsed.industry_keywords) && parsed.industry_keywords.length > 0) {
      await addLog(`> 🏷️ 行业关键词：${parsed.industry_keywords.join(" / ")}`);
    }
    if (parsed.company_type_rule) {
      await addLog(`> 🏭 企业类型：${parsed.company_type_rule}`);
    }
    if (parsed.keyword) {
      await addLog(`> 🔎 最终执行词：${parsed.keyword}`);
    }
    if (parsed.source_engine) {
      await addLog(`> ⚙️ 搜索源：${parsed.source_engine}`);
    }
  };

  const executeTask = async (inputStr) => {
    state.currentTask.id = null;
    state.currentTask.progress = 0;
    state.currentTask.status = "running";
    state.currentTask.phase = "submitting";
    state.currentTask.latestMessage = "正在提交指令";
    state.currentTask.startedAt = null;
    state.currentTask.elapsedSeconds = 0;

    state.taskLogs.splice(0, state.taskLogs.length);
    discoveredCompanyKeys = new Set();
    schedulePersist();
    startElapsedTimer(false);

    await addLog(`> 🚀 TradeOS 任务引擎启动：开始执行指令 [${inputStr}]`);
    await addLog("> 📨 正在将自然语言指令提交至 Agent Command 中枢...");

    try {
      const json = await requestJson("/api/agent/command", {
        method: "POST",
        headers: {
          "Content-Type": "application/json"
        },
        body: JSON.stringify({
          message: inputStr
        })
      });

      if (!json.success) {
        const errMsg = json?.detail || json?.message || "后端执行失败";
        state.currentTask.status = "failed";
        state.currentTask.phase = "failed";
        state.currentTask.progress = 100;
        state.currentTask.latestMessage = errMsg;
        resetElapsedTimer();
        schedulePersist();
        await addLog(`> ❌ 指令执行失败：${errMsg}`);
        return;
      }

      const data = json.data || {};

      if (data.message) {
        await addLog(`> 📌 ${data.message}`);
      }

      if (data.parsed_command) {
        await formatParsedCommand(data.parsed_command);
      }

      if (data.execution_result) {
        const taskId = data.execution_result.task_id || null;
        state.currentTask.id = taskId;
        state.currentTask.status = data.execution_result.status || "queued";
        state.currentTask.phase = data.execution_result.current_step || "queued";
        state.currentTask.progress = Number(data.execution_result.progress_percent || 0);
        state.currentTask.latestMessage =
          data.execution_result.latest_message || "任务已提交，等待执行";
        schedulePersist();

        await addLog(`> ✅ 任务创建成功，Task ID: ${taskId ?? "N/A"}`);
        await addLog(`> ⏳ 当前状态：${state.currentTask.status}`);
        await addLog(`> 🧭 当前步骤：${state.currentTask.phase}`);
        await addLog(`> 📝 最新说明：${state.currentTask.latestMessage}`);

        await fetchTaskSummary(true);

        if (taskId) {
          startTaskPolling(taskId);
        }
      }
    } catch (error) {
      stopTaskPolling();
      resetElapsedTimer();
      state.currentTask.status = "failed";
      state.currentTask.phase = "network_error";
      state.currentTask.progress = 100;
      state.currentTask.latestMessage = error?.message || "无法连接 TradeOS 服务";
      schedulePersist();
      await addLog(`> ❌ 网络故障：${error?.message || "无法连接 TradeOS 服务"}`);
    }
  };

  const forceStopCurrentTask = async () => {
    const taskId = state.currentTask?.id || null;

    if (!taskId) {
      stopTaskPolling();
      resetElapsedTimer();
      state.currentTask.id = null;
      state.currentTask.progress = 0;
      state.currentTask.status = "idle";
      state.currentTask.phase = "等待任务";
      state.currentTask.latestMessage = "";
      state.currentTask.startedAt = null;
      state.currentTask.elapsedSeconds = 0;
      schedulePersist();
      await addLog("> 🧹 已清理前端任务状态，可以重新下发指令");
      return;
    }

    const ok = window.confirm(`确认终止当前卡住的任务 #${taskId} 吗？终止后可以重新下发新任务。`);
    if (!ok) return;

    try {
      await requestJson(`/api/agent/tasks/${taskId}/force-fail`, {
        method: "POST"
      });
      await addLog(`> 🛑 已终止任务 #${taskId}`);
    } catch (error) {
      await addLog(`> ⚠️ 后端终止失败，先清理前端状态：${error?.message || "未知错误"}`);
    }

    stopTaskPolling();
    resetElapsedTimer();

    state.currentTask.id = null;
    state.currentTask.progress = 0;
    state.currentTask.status = "idle";
    state.currentTask.phase = "等待任务";
    state.currentTask.latestMessage = "";
    state.currentTask.startedAt = null;
    state.currentTask.elapsedSeconds = 0;

    schedulePersist();
    await fetchTaskSummary(false).catch(() => {});
  };


  const sendMessage = async () => {
    const text = (state.chatInput || "").trim();

    // 无论后续能不能下任务，输入框都要及时清理
    state.chatInput = "";
    schedulePersist();

    if (!text) return;

    const currentStatus = String(state.currentTask?.status || "").toLowerCase();
    const blockingStatuses = ["running", "queued", "processing", "submitted"];

    if (blockingStatuses.includes(currentStatus)) {
      await addLog("> ⏳ 当前任务执行中，输入框已清空；请稍后再发送新指令，或点击“终止卡住任务”");
      return;
    }

    state.chatMessages.push({
      role: "user",
      content: text
    });

    schedulePersist();
    await scrollChatToBottom();
    await executeTask(text);
  };

  Vue.watch(
    () => ({
      chatInput: state.chatInput,
      chatMessages: state.chatMessages,
      taskLogs: state.taskLogs,
      taskSummary: state.taskSummary,
      currentTask: state.currentTask
    }),
    () => {
      schedulePersist();
    },
    { deep: true }
  );

  const maybeResumeTask = async () => {
    if (!state.currentTask?.id || !isBlockingTaskStatus(state.currentTask.status)) {
      return;
    }

    startElapsedTimer(true);
    startTaskPolling(state.currentTask.id);

    try {
      const task = await fetchTaskDetail(state.currentTask.id, false);

      // 如果后端已经完成/失败，applyTaskDetailToState 会自动归位。
      if (task && isFinalTaskStatus(task.status)) {
        return;
      }
    } catch (error) {
      console.error("恢复任务状态失败：", error);
      await addLog("> ⚠️ 恢复旧任务失败，已自动解除前端锁定");
      resetCurrentTaskToIdle("旧任务恢复失败，已清理");
    }
  };

  window.addEventListener("beforeunload", persistState);

  fetchTaskSummary(false).catch(() => {});
  startSummaryPolling();
  maybeResumeTask().catch(() => {});

  return {
    state,
    sendMessage,
    forceStopCurrentTask,
    scrollChatToBottom
  };
};
