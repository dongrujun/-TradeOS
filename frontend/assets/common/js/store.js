/**
 * [FILE ROLE NOTE] 前端状态存储工具
 * 功能: 负责前端 localStorage/sessionStorage 状态持久化。工作台指令保留、筛选状态记忆通常会用到它。
 * 调用方: workspace、客户池、任务中心等页面脚本
 * 依赖: 依赖浏览器存储 API
 * 删除建议: 不建议删；页面状态会更容易丢失
 */
window.TradeOSApp = window.TradeOSApp || {};

window.TradeOSApp.STORAGE_KEYS = {
  session: "tradeos_session_v1",
  ui: "tradeos_ui_state_v1",
  agentStatePrefix: "tradeos_agent_state_v1"
};

window.TradeOSApp.createBaseState = function createBaseState() {
  return {
    pageStage: "entry", // entry | login | workspace
    activeTab: "agent",

    loginForm: {
      username: "",
      password: ""
    },
    loginLoading: false,
    loginError: "",
    loginShowPassword: false,

    currentUser: null,
    isAuthenticated: false,
    authToken: "",
    authChecked: false,

    redirectAfterLogin: null
  };
};

window.TradeOSApp.saveSession = function saveSession(ctx) {
  const payload = {
    currentUser: ctx.currentUser || null,
    isAuthenticated: !!ctx.isAuthenticated,
    authToken: ctx.authToken || "",
    savedAt: Date.now()
  };

  localStorage.setItem(
    window.TradeOSApp.STORAGE_KEYS.session,
    JSON.stringify(payload)
  );
};

window.TradeOSApp.getSessionPayload = function getSessionPayload() {
  try {
    const raw = localStorage.getItem(window.TradeOSApp.STORAGE_KEYS.session);
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    return parsed && typeof parsed === "object" ? parsed : null;
  } catch (error) {
    console.error("getSessionPayload error:", error);
    return null;
  }
};

window.TradeOSApp.getSessionUser = function getSessionUser() {
  const payload = window.TradeOSApp.getSessionPayload();
  return payload?.currentUser || null;
};

window.TradeOSApp.getAgentStateUserKey = function getAgentStateUserKey(user) {
  const currentUser = user || window.TradeOSApp.getSessionUser();
  if (!currentUser || typeof currentUser !== "object") return "guest";

  return String(
    currentUser.id ||
      currentUser.user_id ||
      currentUser.username ||
      currentUser.email ||
      currentUser.name ||
      "guest"
  ).trim() || "guest";
};

window.TradeOSApp.buildAgentStateKey = function buildAgentStateKey(user) {
  return `${window.TradeOSApp.STORAGE_KEYS.agentStatePrefix}_${window.TradeOSApp.getAgentStateUserKey(user)}`;
};

window.TradeOSApp.createDefaultAgentState = function createDefaultAgentState() {
  return {
    chatInput: "",
    chatMessages: [
      {
        role: "ai",
        content:
          "您好，我是 HX TradeOS 客户研究助手。请告诉我你销售的产品、目标国家和买家类型，例如：‘找印度尼西亚30家制药厂和包装设备经销商，需要独立官网’。"
      }
    ],
    taskLogs: [],
    taskSummary: {
      total: 0,
      queued: 0,
      running: 0,
      success: 0,
      failed: 0
    },
    currentTask: {
      id: null,
      progress: 0,
      status: "idle",
      phase: "等待任务",
      latestMessage: "",
      startedAt: null,
      elapsedSeconds: 0
    }
  };
};

window.TradeOSApp.saveAgentState = function saveAgentState(agentState, user) {
  if (!agentState || typeof agentState !== "object") return;

  const key = window.TradeOSApp.buildAgentStateKey(user);
  const payload = {
    chatInput: "",
    chatMessages: Array.isArray(agentState.chatMessages)
      ? agentState.chatMessages.slice(-100)
      : [],
    taskLogs: Array.isArray(agentState.taskLogs)
      ? agentState.taskLogs.slice(-300)
      : [],
    taskSummary: {
      total: Number(agentState.taskSummary?.total || 0),
      queued: Number(agentState.taskSummary?.queued || 0),
      running: Number(agentState.taskSummary?.running || 0),
      success: Number(agentState.taskSummary?.success || 0),
      failed: Number(agentState.taskSummary?.failed || 0)
    },
    currentTask: {
      id: agentState.currentTask?.id ?? null,
      progress: Number(agentState.currentTask?.progress || 0),
      status: agentState.currentTask?.status || "idle",
      phase: agentState.currentTask?.phase || "等待任务",
      latestMessage: agentState.currentTask?.latestMessage || "",
      startedAt: agentState.currentTask?.startedAt || null,
      elapsedSeconds: Number(agentState.currentTask?.elapsedSeconds || 0)
    },
    savedAt: Date.now()
  };

  localStorage.setItem(key, JSON.stringify(payload));
};

window.TradeOSApp.restoreAgentState = function restoreAgentState(user) {
  try {
    const key = window.TradeOSApp.buildAgentStateKey(user);
    const raw = localStorage.getItem(key);

    if (!raw) {
      return window.TradeOSApp.createDefaultAgentState();
    }

    const parsed = JSON.parse(raw);
    const defaults = window.TradeOSApp.createDefaultAgentState();

    const currentTask = {
      ...defaults.currentTask,
      ...(parsed?.currentTask || {})
    };

    const status = String(currentTask.status || "idle").toLowerCase();
    const blockingStatuses = ["running", "queued", "processing", "submitted"];

    const savedAt = Number(parsed?.savedAt || 0);
    const now = Date.now();
    const staleMs = 15 * 60 * 1000;

    // 核心修复：
    // localStorage 里的 running / queued 不能永久锁死前端。
    // 超过 15 分钟仍未恢复成功，直接视为陈旧任务，恢复为 idle。
    if (blockingStatuses.includes(status) && savedAt && now - savedAt > staleMs) {
      currentTask.id = null;
      currentTask.progress = 0;
      currentTask.status = "idle";
      currentTask.phase = "等待任务";
      currentTask.latestMessage = "";
      currentTask.startedAt = null;
      currentTask.elapsedSeconds = 0;
    }

    return {
      chatInput: "",
      chatMessages:
        Array.isArray(parsed?.chatMessages) && parsed.chatMessages.length
          ? parsed.chatMessages
          : defaults.chatMessages,
      taskLogs: Array.isArray(parsed?.taskLogs) ? parsed.taskLogs : [],
      taskSummary: {
        ...defaults.taskSummary,
        ...(parsed?.taskSummary || {})
      },
      currentTask
    };
  } catch (error) {
    console.error("restoreAgentState error:", error);
    return window.TradeOSApp.createDefaultAgentState();
  }
};

window.TradeOSApp.clearAgentState = function clearAgentState(user) {
  const key = window.TradeOSApp.buildAgentStateKey(user);
  localStorage.removeItem(key);
};

window.TradeOSApp.clearSession = function clearSession(ctx) {
  const currentUser = ctx?.currentUser || window.TradeOSApp.getSessionUser();

  if (ctx) {
    ctx.currentUser = null;
    ctx.isAuthenticated = false;
    ctx.authToken = "";
  }

  if (currentUser) {
    window.TradeOSApp.clearAgentState(currentUser);
  }

  localStorage.removeItem(window.TradeOSApp.STORAGE_KEYS.session);
};

window.TradeOSApp.restoreSession = function restoreSession(ctx) {
  try {
    const raw = localStorage.getItem(window.TradeOSApp.STORAGE_KEYS.session);
    if (!raw) {
      ctx.currentUser = null;
      ctx.isAuthenticated = false;
      ctx.authToken = "";
      ctx.authChecked = true;
      return false;
    }

    const parsed = JSON.parse(raw);

    if (!parsed || !parsed.isAuthenticated || !parsed.currentUser) {
      window.TradeOSApp.clearSession(ctx);
      ctx.authChecked = true;
      return false;
    }

    ctx.currentUser = parsed.currentUser;
    ctx.isAuthenticated = true;
    ctx.authToken = parsed.authToken || "";
    ctx.authChecked = true;
    return true;
  } catch (error) {
    console.error("restoreSession error:", error);
    window.TradeOSApp.clearSession(ctx);
    ctx.authChecked = true;
    return false;
  }
};

window.TradeOSApp.saveUiState = function saveUiState(ctx) {
  const payload = {
    activeTab: ctx.activeTab || "agent",
    pageStage: ctx.pageStage || "entry",
    savedAt: Date.now()
  };

  localStorage.setItem(
    window.TradeOSApp.STORAGE_KEYS.ui,
    JSON.stringify(payload)
  );
};

window.TradeOSApp.restoreUiState = function restoreUiState(ctx) {
  try {
    const raw = localStorage.getItem(window.TradeOSApp.STORAGE_KEYS.ui);
    if (!raw) return;

    const parsed = JSON.parse(raw);
    if (!parsed || typeof parsed !== "object") return;

    if (parsed.activeTab) {
      ctx.activeTab = parsed.activeTab;
    }
  } catch (error) {
    console.error("restoreUiState error:", error);
  }
};

window.TradeOSApp.setRedirectAfterLogin = function setRedirectAfterLogin(ctx, target) {
  ctx.redirectAfterLogin = target || {
    pageStage: "workspace",
    activeTab: "agent"
  };
};

window.TradeOSApp.consumeRedirectAfterLogin = function consumeRedirectAfterLogin(ctx) {
  const target = ctx.redirectAfterLogin || null;
  ctx.redirectAfterLogin = null;
  return target;
};

window.TradeOSApp.goToLoginWithRedirect = function goToLoginWithRedirect(ctx, target) {
  window.TradeOSApp.setRedirectAfterLogin(
    ctx,
    target || {
      pageStage: "workspace",
      activeTab: ctx.activeTab || "agent"
    }
  );
  ctx.pageStage = "login";
};

window.TradeOSApp.enterWorkspace = function enterWorkspace(ctx, options = {}) {
  ctx.pageStage = "workspace";
  if (options.activeTab) {
    ctx.activeTab = options.activeTab;
  }
  window.TradeOSApp.saveUiState(ctx);
};

window.TradeOSApp.logout = function logout(ctx) {
  window.TradeOSApp.clearSession(ctx);
  ctx.redirectAfterLogin = null;
  ctx.pageStage = "login";
};

window.TradeOSApp.buildWorkspaceUrl = function buildWorkspaceUrl(tab = "agent") {
  return `index.html?stage=workspace&tab=${encodeURIComponent(tab)}`;
};

window.TradeOSApp.goWorkspace = function goWorkspace(tab = "agent") {
  window.location.href = window.TradeOSApp.buildWorkspaceUrl(tab);
};

window.TradeOSApp.goTaskCenter = function goTaskCenter() {
  window.location.href = "task-center.html?from=workspace";
};

window.TradeOSApp.goDashboardPage = function goDashboardPage() {
  window.location.href = "dashboard.html?from=workspace";
};
