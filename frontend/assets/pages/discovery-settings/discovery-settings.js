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
    var catalog = data.customs_markets_catalog || [];
    var providers = data.customs_providers || [];
    if (!providers.length && data.customs_provider) providers = [data.customs_provider];

    var links = document.getElementById("customsProviderLinks");
    if (links) {
      links.innerHTML = "";
      providers.forEach(function (p) {
        if (!p) return;
        var wrap = document.createElement("div");
        wrap.className = "ds-customs__prov";
        var a = document.createElement("a");
        a.className = "ds-customs__link";
        a.target = "_blank";
        a.rel = "noopener noreferrer";
        a.href = p.portal_url || p.apply_url || "#";
        a.textContent = p.portal_label || p.label || p.id;
        wrap.appendChild(a);
        var countries = p.countries || [];
        if (countries.length) {
          var details = document.createElement("details");
          details.className = "ds-coverage";
          var summary = document.createElement("summary");
          summary.textContent =
            "覆盖国家（" + (p.countries_count || countries.length) + "）· 点击展开";
          details.appendChild(summary);
          if (p.countries_note) {
            var note = document.createElement("p");
            note.className = "ds-hint";
            note.textContent = p.countries_note;
            details.appendChild(note);
          }
          var chips = document.createElement("div");
          chips.className = "ds-coverage__chips";
          countries.forEach(function (name) {
            var chip = document.createElement("span");
            chip.className = "ds-coverage__chip";
            chip.textContent = name;
            chips.appendChild(chip);
          });
          details.appendChild(chips);
          wrap.appendChild(details);
        }
        links.appendChild(wrap);
      });
    }

    var portalHint = document.getElementById("customsPortalHint");
    if (portalHint) {
      portalHint.textContent =
        "到 ERP「找客户平台配置」申请并填写 ImportYeti / Volza / Won.dev 的 API Key。未配 Key 的市场不可选；已配但查询待接通的会灰显提示。";
    }
    var hint = document.getElementById("customsBillingHint");
    if (hint) {
      hint.textContent = "海关按各供应商积分计费，与 SERP 搜索页分开。";
    }

    var list = document.getElementById("customsMarketList");
    if (!list) return;
    list.innerHTML = "";
    catalog.forEach(function (meta) {
      if (!meta || !meta.id) return;
      var ok = !!meta.configured;
      var ready = !!meta.query_ready;
      var canSelect = ok && ready;
      var label = document.createElement("label");
      label.className = "ds-check" + (canSelect ? "" : " is-disabled");
      var input = document.createElement("input");
      input.type = "checkbox";
      input.setAttribute("data-market", meta.id);
      input.disabled = !canSelect;
      input.checked = canSelect && selected.indexOf(meta.id) >= 0;
      var span = document.createElement("span");
      span.textContent =
        (meta.label || meta.id) +
        (meta.provider_label ? " · " + meta.provider_label : "");
      var em = document.createElement("em");
      em.className = "ds-key " + (ok ? "is-ok" : "is-bad");
      em.textContent = meta.status_hint || (ok ? (ready ? "可用" : "查询待接通") : "未配 Key");
      label.appendChild(input);
      label.appendChild(span);
      label.appendChild(em);
      list.appendChild(label);
    });
  }

  function readCustomsMarkets() {
    var out = [];
    var list = document.getElementById("customsMarketList");
    if (!list) return out;
    Array.prototype.forEach.call(list.querySelectorAll("input[data-market]"), function (el) {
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
