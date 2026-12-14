(function () {
  "use strict";

  var statusEl = document.getElementById("dsStatus");
  var walletEl = document.getElementById("dsWallet");
  var walletTextEl = document.getElementById("dsWalletText");
  var walletSnapEl = document.getElementById("dsWalletSnap");
  var walletRefreshBtn = document.getElementById("dsWalletRefresh");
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

  function renderWallet(w, per, snap) {
    if (!walletEl) return;
    var lines = [];
    var unreachable = !!(w && w.wallet_unreachable);
    if (unreachable) {
      lines.push("AI 钱包：暂不可达（" + ((w && w.price_error) || "请检查计费配置") + "）");
      walletEl.classList.add("is-warn");
    } else {
      walletEl.classList.remove("is-warn");
      var avail = w && w.available_minor;
      if (avail == null) lines.push("AI 余额：—");
      else lines.push("AI 可用余额：" + (Number(avail) / 100).toFixed(2) + " 元");
      if (per == null || per === "") lines.push("搜索单价：未配置（平台需配置 TradeosDiscovery call 价）");
      else lines.push("搜索单价：约 " + Number(per).toFixed(2) + " 元/页");
      if (w && w.billing_ready) lines.push("计费状态：就绪（与开单/助手同一钱包）");
      else lines.push("计费状态：未就绪" + (w && w.price_error ? "（" + w.price_error + "）" : ""));
    }
    if (walletTextEl) walletTextEl.textContent = lines.join(" · ");
    else walletEl.textContent = lines.join(" · ");
    walletEl.hidden = false;

    if (walletSnapEl) {
      if (snap && (snap.synced_at || snap.table)) {
        var yuan = snap.available_minor == null ? "—" : (Number(snap.available_minor) / 100).toFixed(2) + " 元";
        walletSnapEl.hidden = false;
        walletSnapEl.textContent =
          "企业库 " +
          (snap.table || "trade_ai_wallet") +
          " 快照：" +
          yuan +
          (snap.synced_at ? " · 同步于 " + snap.synced_at + " UTC" : "");
      } else {
        walletSnapEl.hidden = true;
        walletSnapEl.textContent = "";
      }
    }
  }

  function fillWallet(data) {
    var w = data.wallet || {};
    var snap = data.wallet_snapshot || w.enterprise_snapshot || null;
    renderWallet(w, data.serp_per_call_yuan, snap);
  }

  function catalogById(catalog) {
    var map = {};
    (catalog || []).forEach(function (m) {
      if (m && m.id) map[m.id] = m;
    });
    return map;
  }

  function fillCustomsMarkets(data) {
    var selected = data.customs_markets || [];
    if ((!selected || !selected.length) && data.include_customs) selected = ["us"];
    var cat = catalogById(data.customs_markets_catalog);
    var provider = data.customs_provider || {};
    var portal = document.getElementById("customsPortalLink");
    if (portal) {
      portal.href =
        provider.portal_url ||
        (provider.configured ? provider.account_url : provider.apply_url) ||
        "https://www.importyeti.com/yeti-api";
      portal.textContent =
        provider.portal_label ||
        (provider.configured ? "查看 ImportYeti 积分与 Key" : "申请 ImportYeti API");
    }
    var portalHint = document.getElementById("customsPortalHint");
    if (portalHint) {
      portalHint.textContent =
        provider.portal_hint ||
        "打开官网申请账号；开通后把 API Key 配到服务器环境变量 IMPORTYETI_API_KEY";
    }
    var hint = document.getElementById("customsBillingHint");
    if (hint) {
      hint.textContent =
        provider.billing_hint ||
        "海关按 ImportYeti 积分计费，与 SERP 搜索页分开。其它国家以后可按同样方式加市场。";
    }
    [
      { id: "us", el: "customs_us", keyEl: "customsKeyUs" },
      { id: "mx", el: "customs_mx", keyEl: "customsKeyMx" },
    ].forEach(function (row) {
      var input = document.getElementById(row.el);
      var keyBadge = document.getElementById(row.keyEl);
      var meta = cat[row.id] || {};
      var ok = !!meta.configured || !!provider.configured;
      if (input) {
        input.disabled = !ok;
        input.checked = ok && selected.indexOf(row.id) >= 0;
        if (input.parentElement) input.parentElement.classList.toggle("is-disabled", !ok);
      }
      if (keyBadge) {
        keyBadge.textContent = ok ? "Key：已配置" : "Key：未配置";
        keyBadge.classList.toggle("is-ok", ok);
        keyBadge.classList.toggle("is-bad", !ok);
      }
    });
  }

  function readCustomsMarkets() {
    var out = [];
    ["customs_us", "customs_mx"].forEach(function (id) {
      var el = document.getElementById(id);
      if (el && !el.disabled && el.checked) {
        var m = el.getAttribute("data-market");
        if (m) out.push(m);
      }
    });
    return out;
  }

  function refreshWallet() {
    if (walletRefreshBtn) walletRefreshBtn.disabled = true;
    return api("/api/discovery/wallet")
      .then(function (res) {
        var data = (res && res.data) || {};
        renderWallet(data, data.per_call_yuan, data.enterprise_snapshot || null);
      })
      .catch(function (err) {
        renderWallet(
          { wallet_unreachable: true, price_error: (err && err.message) || "刷新失败" },
          null,
          null
        );
      })
      .finally(function () {
        if (walletRefreshBtn) walletRefreshBtn.disabled = false;
      });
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
    var ecom = document.getElementById("include_ecommerce");
    if (ecom) ecom.checked = !!data.include_ecommerce;
    fillCustomsMarkets(data);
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
        statusEl.textContent = "企业搜索配置（密钥来自企业管理库，不在此录入）";
        // Live ERP balance in background; settings already shows enterprise snapshot
        refreshWallet();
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
      include_ecommerce: !!(document.getElementById("include_ecommerce") || {}).checked,
      customs_markets: readCustomsMarkets(),
      include_customs: readCustomsMarkets().length > 0,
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

  if (walletRefreshBtn) {
    walletRefreshBtn.addEventListener("click", function () {
      refreshWallet();
    });
  }

  load();
})();
