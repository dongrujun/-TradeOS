const form = document.getElementById("loginForm");
const msg = document.getElementById("loginMsg");

form.addEventListener("submit", async (e) => {
  e.preventDefault();

  const payload = Object.fromEntries(new FormData(form).entries());
  const btn = form.querySelector("button");

  btn.disabled = true;
  btn.textContent = "登录中...";
  msg.textContent = "";

  try {
    const res = await fetch("/api/auth/login", {
      method: "POST",
      headers: {
        "Content-Type": "application/json"
      },
      body: JSON.stringify(payload)
    });

    const data = await res.json();

    if (!res.ok || data.success === false) {
      throw new Error(data.detail || data.message || "登录失败");
    }

    const token =
      data.token ||
      data.authToken ||
      data?.data?.token ||
      data?.data?.authToken ||
      "";

    const user =
      data.user ||
      data?.data?.user ||
      null;

    if (!token || !user) {
      console.error("登录接口原始返回：", data);
      throw new Error("登录接口返回异常：缺少 token 或 user");
    }

    setWaSession({
      token,
      authToken: token,
      user,
      loginAt: Date.now()
    });

    const params = new URLSearchParams(location.search);
    const redirect = params.get("redirect") || "chat.html";

    location.href = redirect;
  } catch (e) {
    msg.textContent = e.message || "登录失败";
  } finally {
    btn.disabled = false;
    btn.textContent = "登录";
  }
});
