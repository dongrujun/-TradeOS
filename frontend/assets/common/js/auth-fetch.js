/**
 * 全局请求增强：
 * 自动给 /api 请求携带当前登录身份。
 * 同时带 Authorization 和 X-User-Id，避免动作记录变成“未登录用户”。
 */
window.TradeOSApp = window.TradeOSApp || {};

(function installTradeOSAuthFetch() {
  if (window.__TRADEOS_AUTH_FETCH_INSTALLED__) return;
  window.__TRADEOS_AUTH_FETCH_INSTALLED__ = true;

  const rawFetch = window.fetch.bind(window);

  function readSession() {
    try {
      const raw = localStorage.getItem("tradeos_session_v1");
      if (!raw) return null;
      const session = JSON.parse(raw);
      return session && typeof session === "object" ? session : null;
    } catch (error) {
      console.warn("[auth-fetch] read session failed:", error);
      return null;
    }
  }

  function withPublicBase(url) {
    if (typeof window.tradeosUrl === "function") return window.tradeosUrl(url);
    return url;
  }

  function shouldAttach(input) {
    try {
      const url = typeof input === "string" ? input : input?.url || "";
      if (!url) return false;

      if (url.startsWith("/api/") || url.startsWith("/tradeos/api/")) return true;
      if (url.startsWith("./api/")) return true;

      const parsed = new URL(url, window.location.origin);
      return (
        parsed.origin === window.location.origin &&
        (parsed.pathname.startsWith("/api/") || parsed.pathname.startsWith("/tradeos/api/"))
      );
    } catch (error) {
      return false;
    }
  }

  function buildHeaders(input, init) {
    const headers = new Headers();

    if (input instanceof Request) {
      input.headers.forEach((value, key) => headers.set(key, value));
    }

    if (init && init.headers) {
      const initHeaders = new Headers(init.headers);
      initHeaders.forEach((value, key) => headers.set(key, value));
    }

    return headers;
  }

  window.fetch = function tradeOSFetch(input, init = {}) {
    let nextInput = input;
    if (typeof input === "string") {
      nextInput = withPublicBase(input);
    }

    if (!shouldAttach(nextInput)) {
      return rawFetch(nextInput, init);
    }

    const session = readSession();
    const token = session?.authToken || "";
    const currentUser = session?.currentUser || {};
    const userId = currentUser.id || currentUser.user_id || "";
    const userName = currentUser.display_name || currentUser.name || currentUser.username || "";

    const headers = buildHeaders(nextInput, init);

    if (token && !headers.has("Authorization")) {
      headers.set("Authorization", `Bearer ${token}`);
    }

    if (userId && !headers.has("X-User-Id")) {
      headers.set("X-User-Id", String(userId));
    }

    // 中文名字不作为主识别依据，只做辅助；后端主要靠 X-User-Id 回查 app_users
    if (userName && !headers.has("X-User-Name")) {
      headers.set("X-User-Name", encodeURIComponent(String(userName)));
    }

    return rawFetch(nextInput, {
      ...init,
      headers
    });
  };
})();

