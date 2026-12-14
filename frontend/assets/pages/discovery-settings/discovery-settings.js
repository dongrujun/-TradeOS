(function () {
  "use strict";

  var statusEl = document.getElementById("dsStatus");
  var walletEl = document.getElementById("dsWallet");
  var form = document.getElementById("dsForm");
  var msgEl = document.getElementById("dsMsg");
  var saveBtn = document.getElementById("dsSave");

  function api(path, options) {
    var opts = options || {};
    var method = opts.method || "GET";
    var body = opts.body;
    var headers = { Accept: "application/json" };
    if (body) headers["Content-Type"] = "application/json";
    return fetch(path, {
      method: method,
      headers: headers,
      body: body ? JSON.stringify(body) : undefined,
    }).then(function (resp) {
      return resp.json().then(function (data) {
        if (!resp.ok) {
          var detail = (data && (data.detail || data.message)) || ("HTTP " + resp.status);
          throw new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
        }
        return data;
      });
    });
  }

  function setKeyBadge(el, ok) {
    if (!el) return;
    el.textContent = ok ? "平台密钥：已配置" : "平台密钥：未配置";
    el.classList.toggle("is-ok", !!ok);
    el.classList.toggle("is-bad", !ok);
  }

  function fillWallet(data) {
    if (!walletEl) return;
    var w = data.wallet || {};
    var per = data.serp_per_call_yuan;
    var avail = w.available_minor;
    var lines = [];
    if (w.wallet_unreachable) {
      lines.push("AI 钱包：暂不可达（" + (w.price_error || "请检查计费配置") + "）");
      walletEl.classList.add("is-warn");
    } else {
      walletEl.classList.remove("is-warn");
      if (avail == null) lines.push("AI 余额：—");
      else lines.push("AI 可用余额：" + (Number(avail) / 100).toFixed(2) + " 元");
      if (per == null || per === "") lines.push("搜索单价：未配置（平台需配置 TradeosDiscovery call 价）");
      else lines.push("搜索单价：约 " + Number(per).toFixed(2) + " 元/页");
      if (w.billing_ready) lines.push("计费状态：就绪（与开单/助手同一钱包）");
      else lines.push("计费状态：未就绪" + (w.price_error ? "（" + w.price_error + "）" : ""));
    }
    walletEl.hidden = false;
    walletEl.textContent = lines.join(" · ");
  }

  function fillForm(data) {
    document.getElementById("primary_engine").value = data.primary_engine || "dataforseo";
    document.getElementById("fallback_engine").value = data.fallback_engine || "";
    document.getElementById("enable_dataforseo").checked = !!data.enable_dataforseo;
    document.getElementById("enable_brightdata").checked = !!data.enable_brightdata;
    document.getElementById("max_search_pages").value = data.max_search_pages || 12;
    document.getElementById("max_candidates").value = data.max_candidates || 120;
    document.getElementById("max_ai_reviews").value = data.max_ai_reviews || 60;
    document.getElementById("use_ai_review").checked = data.use_ai_review !== false;
    document.getElementById("billing_enabled").checked = data.billing_enabled !== false;
    var keys = data.platform_keys || {};
    setKeyBadge(document.getElementById("keyDfs"), !!keys.dataforseo_configured);
    setKeyBadge(document.getElementById("keyBd"), !!keys.brightdata_configured);
    fillWallet(data);
  }

  function showMsg(text, isError) {
    if (!msgEl) return;
    msgEl.hidden = !text;
    msgEl.textContent = text || "";
    msgEl.classList.toggle("is-error", !!isError);
  }

  function load() {
    statusEl.textContent = "加载中…";
    statusEl.classList.remove("is-error");
    return api("/api/discovery/settings")
      .then(function (res) {
        var data = (res && res.data) || res;
        fillForm(data || {});
        form.hidden = false;
        statusEl.textContent = "企业搜索配置（密钥仅平台 .env，不入库）";
      })
      .catch(function (err) {
        statusEl.classList.add("is-error");
        statusEl.textContent = (err && err.message) || "加载失败";
      });
  }

  form.addEventListener("submit", function (e) {
    e.preventDefault();
    showMsg("");
    saveBtn.disabled = true;
    var payload = {
      primary_engine: document.getElementById("primary_engine").value,
      fallback_engine: document.getElementById("fallback_engine").value || null,
      enable_dataforseo: document.getElementById("enable_dataforseo").checked,
      enable_brightdata: document.getElementById("enable_brightdata").checked,
      max_search_pages: Number(document.getElementById("max_search_pages").value),
      max_candidates: Number(document.getElementById("max_candidates").value),
      max_ai_reviews: Number(document.getElementById("max_ai_reviews").value),
      use_ai_review: document.getElementById("use_ai_review").checked,
      billing_enabled: document.getElementById("billing_enabled").checked,
    };
    api("/api/discovery/settings", { method: "PUT", body: payload })
      .then(function (res) {
        var data = (res && res.data) || res;
        fillForm(data || {});
        showMsg("已保存");
      })
      .catch(function (err) {
        showMsg((err && err.message) || "保存失败", true);
      })
      .finally(function () {
        saveBtn.disabled = false;
      });
  });

  load();
})();
