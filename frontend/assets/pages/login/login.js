window.TradeOSApp = window.TradeOSApp || {};

window.TradeOSApp.createLoginModule = function createLoginModule(ctx) {
  async function requestLogin(username, password) {
    const response = await fetch("/api/auth/login", {
      method: "POST",
      headers: {
        "Content-Type": "application/json"
      },
      body: JSON.stringify({
        username,
        password
      })
    });

    let payload = null;

    try {
      payload = await response.json();
    } catch (error) {
      payload = null;
    }

    if (!response.ok || !payload || payload.success === false) {
      const message =
        payload?.detail ||
        payload?.message ||
        "登录失败，请检查账号和密码";
      throw new Error(message);
    }

    const data = payload.data || {};
    const token = data.token || "";
    const user = data.user || null;

    if (!token || !user) {
      throw new Error("登录接口返回异常：缺少 token 或 user");
    }

    return {
      token,
      user
    };
  }

  function normalizeUser(user) {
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

  function enterAfterLogin() {
    const redirectTarget = window.TradeOSApp.consumeRedirectAfterLogin(ctx);

    if (redirectTarget) {
      window.TradeOSApp.enterWorkspace(ctx, {
        activeTab: redirectTarget.activeTab || "agent"
      });
    } else {
      window.TradeOSApp.enterWorkspace(ctx, {
        activeTab: ctx.activeTab || "agent"
      });
    }
  }

  async function handleRealLogin() {
    const username = String(ctx.loginForm.username || "").trim();
    const password = String(ctx.loginForm.password || "");

    ctx.loginError = "";

    if (!username) {
      ctx.loginError = "请输入账号";
      return;
    }

    if (!password) {
      ctx.loginError = "请输入密码";
      return;
    }

    if (ctx.loginLoading) return;

    ctx.loginLoading = true;

    try {
      const result = await requestLogin(username, password);

      ctx.currentUser = normalizeUser(result.user);
      ctx.isAuthenticated = true;
      ctx.authToken = result.token;
      ctx.loginError = "";

      window.TradeOSApp.saveSession(ctx);

      enterAfterLogin();
    } catch (error) {
      console.error("login failed:", error);
      ctx.loginError = error?.message || "登录失败，请稍后重试";
    } finally {
      ctx.loginLoading = false;
    }
  }

  return {
    // index.html 现在绑定的是 handleFakeLogin，为了不大改页面结构，这里保留函数名。
    handleFakeLogin: handleRealLogin,
    handleRealLogin
  };
};
