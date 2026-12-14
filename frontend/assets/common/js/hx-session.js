/**
 * HX TradeOS 会话（localStorage tradeos_session_v1）
 */
(function (global) {
  "use strict";

  var KEY = "tradeos_session_v1";
  var UI_KEY = "tradeos_ui_state_v1";

  function readSession() {
    try {
      var raw = localStorage.getItem(KEY);
      if (!raw) return null;
      var session = JSON.parse(raw);
      if (!session || typeof session !== "object") return null;
      return session;
    } catch (e) {
      return null;
    }
  }

  function isLoggedIn() {
    var s = readSession();
    return !!(s && s.isAuthenticated && s.currentUser);
  }

  function getToken() {
    var s = readSession();
    return (s && s.authToken) || "";
  }

  function getUser() {
    var s = readSession();
    return (s && s.currentUser) || null;
  }

  function saveSession(payload) {
    localStorage.setItem(
      KEY,
      JSON.stringify({
        currentUser: payload.currentUser || null,
        isAuthenticated: !!payload.isAuthenticated,
        authToken: payload.authToken || "",
        savedAt: Date.now()
      })
    );
  }

  function clearSession() {
    localStorage.removeItem(KEY);
  }

  function requireLogin(loginUrl) {
    if (isLoggedIn()) return true;
    var url = loginUrl || "./login.html";
    window.location.replace(url);
    return false;
  }

  function normalizeUser(user) {
    user = user || {};
    return {
      id: user.id,
      user_id: user.id,
      username: user.username || "",
      name: user.display_name || user.username || "未命名用户",
      display_name: user.display_name || user.username || "未命名用户",
      role: user.role || "sales",
      status: user.status || "active",
      loginAt: new Date().toISOString()
    };
  }

  function saveUiState(partial) {
    try {
      var prev = {};
      var raw = localStorage.getItem(UI_KEY);
      if (raw) prev = JSON.parse(raw) || {};
      localStorage.setItem(UI_KEY, JSON.stringify(Object.assign({}, prev, partial || {})));
    } catch (e) {
      /* ignore */
    }
  }

  function readUiState() {
    try {
      var raw = localStorage.getItem(UI_KEY);
      return raw ? JSON.parse(raw) || {} : {};
    } catch (e) {
      return {};
    }
  }

  global.HxSession = {
    KEY: KEY,
    read: readSession,
    isLoggedIn: isLoggedIn,
    getToken: getToken,
    getUser: getUser,
    save: saveSession,
    clear: clearSession,
    requireLogin: requireLogin,
    normalizeUser: normalizeUser,
    saveUiState: saveUiState,
    readUiState: readUiState
  };
})(window);
