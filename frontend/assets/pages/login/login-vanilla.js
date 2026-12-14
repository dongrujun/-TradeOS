/**
 * 原生登录页
 */
(function () {
  "use strict";

  var usernameEl = document.getElementById("loginUsername");
  var passwordEl = document.getElementById("loginPassword");
  var errorEl = document.getElementById("loginError");
  var btnLogin = document.getElementById("btnLogin");
  var btnToggle = document.getElementById("btnTogglePwd");
  var btnBack = document.getElementById("btnBackEntry");
  var showPwd = false;
  var loading = false;

  function nextUrl() {
    var params = new URLSearchParams(location.search);
    var next = params.get("next") || "";
    if (next && next.charAt(0) === "." || (next && next.charAt(0) === "/")) {
      return next;
    }
    return "./index.html?stage=workspace&tab=agent";
  }

  function showError(msg) {
    if (!msg) {
      errorEl.hidden = true;
      errorEl.textContent = "";
      return;
    }
    errorEl.hidden = false;
    errorEl.textContent = msg;
  }

  async function doLogin() {
    if (loading) return;
    var username = String(usernameEl.value || "").trim();
    var password = String(passwordEl.value || "");
    showError("");
    if (!username) {
      showError("请输入账号");
      return;
    }
    if (!password) {
      showError("请输入密码");
      return;
    }

    loading = true;
    btnLogin.disabled = true;
    btnLogin.textContent = "正在登录…";

    try {
      var response = await fetch("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json; charset=utf-8" },
        body: JSON.stringify({ username: username, password: password })
      });
      var payload = null;
      try {
        payload = await response.json();
      } catch (e) {
        payload = null;
      }
      if (!response.ok || !payload || payload.success === false) {
        throw new Error((payload && (payload.detail || payload.message)) || "登录失败，请检查账号和密码");
      }
      var data = payload.data || {};
      var token = data.token || "";
      var user = data.user || null;
      if (!token || !user) throw new Error("登录接口返回异常：缺少 token 或 user");

      HxSession.save({
        currentUser: HxSession.normalizeUser(user),
        isAuthenticated: true,
        authToken: token
      });
      HxSession.saveUiState({ pageStage: "workspace", activeTab: "agent" });
      location.href = nextUrl();
    } catch (error) {
      showError(error.message || "登录失败，请稍后重试");
      loading = false;
      btnLogin.disabled = false;
      btnLogin.textContent = "登录进入";
    }
  }

  btnToggle.addEventListener("click", function () {
    showPwd = !showPwd;
    passwordEl.type = showPwd ? "text" : "password";
    btnToggle.textContent = showPwd ? "隐藏" : "显示";
  });
  btnBack.addEventListener("click", function () {
    location.href = "./entry.html";
  });
  btnLogin.addEventListener("click", doLogin);
  passwordEl.addEventListener("keydown", function (e) {
    if (e.key === "Enter") doLogin();
  });
  usernameEl.addEventListener("keydown", function (e) {
    if (e.key === "Enter") passwordEl.focus();
  });

  // 已登录则直接进工作台
  if (HxSession.isLoggedIn()) {
    location.replace(nextUrl());
  }
})();
