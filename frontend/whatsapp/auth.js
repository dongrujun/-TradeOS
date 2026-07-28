/**
 * WhatsApp 模块认证逻辑：
 * 不单独登录，不单独注册。
 * 直接复用 TradeOS 主系统登录态。
 */

function safeJson(v) {
  try {
    return JSON.parse(v || "{}");
  } catch (e) {
    return {};
  }
}

function findMainSystemSession() {
  const stores = [localStorage, sessionStorage];

  for (const store of stores) {
    for (let i = 0; i < store.length; i++) {
      const key = store.key(i);
      const raw = store.getItem(key);
      const obj = safeJson(raw);

      const token =
        obj.authToken ||
        obj.token ||
        obj.accessToken ||
        obj?.session?.authToken ||
        obj?.session?.token ||
        obj?.data?.token ||
        "";

      const user =
        obj.user ||
        obj.currentUser ||
        obj?.session?.user ||
        obj?.data?.user ||
        null;

      if (token && user && user.id) {
        return {
          token,
          authToken: token,
          user,
          sourceKey: key
        };
      }
    }
  }

  return {};
}

function getWaSession() {
  return findMainSystemSession();
}

function getToken() {
  const s = getWaSession();
  return s.token || s.authToken || "";
}

function getCurrentUser() {
  const s = getWaSession();
  return s.user || null;
}

async function waAuthFetch(url, options = {}) {
  const token = getToken();
  const user = getCurrentUser();
  const headers = new Headers(options.headers || {});

  if (token && !headers.has("Authorization")) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  if (user && user.id && !headers.has("X-User-Id")) {
    headers.set("X-User-Id", String(user.id));
  }

  return fetch(url, {
    ...options,
    headers
  });
}

async function checkLoginOrRedirect() {
  const token = getToken();
  const user = getCurrentUser();

  if (!token || !user || !user.id) {
    alert("请先登录主系统，再进入 WhatsApp 触达模块。");
    window.location.href = "/index.html";
    return false;
  }

  try {
    const res = await waAuthFetch("/api/auth/me");
    const data = await res.json();
    const realUser = data?.data?.user || data?.user || null;

    if (!realUser || !realUser.id || realUser.role === "guest") {
      alert("当前登录态无效，请重新登录主系统。");
      window.location.href = "/index.html";
      return false;
    }

    window.__WA_CURRENT_USER__ = realUser;
    return true;
  } catch (e) {
    alert("登录态校验失败，请重新登录主系统。");
    window.location.href = "/index.html";
    return false;
  }
}
