/**
 * 企业大脑面板（原生，核心字段读写）
 */
(function () {
  "use strict";

  var D = window.HxDom;
  var state = { loading: false, saving: false, profile: {}, notice: "" };

  async function requestJson(url, options) {
    var response = await fetch(url, options || {});
    var data = await response.json();
    if (!response.ok || data.success === false) {
      throw new Error(data.detail || data.message || "请求失败");
    }
    return data;
  }

  function val(id) {
    var el = document.getElementById(id);
    return el ? String(el.value || "").trim() : "";
  }

  function setVal(id, v) {
    var el = document.getElementById(id);
    if (el) el.value = v == null ? "" : String(v);
  }

  function showNotice(text, type) {
    var el = document.getElementById("brainNotice");
    if (!el) return;
    if (!text) {
      el.hidden = true;
      return;
    }
    el.hidden = false;
    el.className = "brain-notice is-" + (type || "info");
    el.textContent = text;
  }

  function fillForm(p) {
    p = p || {};
    setVal("brainCompanyName", p.company_name || "");
    setVal("brainBrandName", p.brand_name || "");
    setVal("brainWebsite", p.website || "");
    setVal("brainCountry", p.country || p.region || "");
    setVal("brainIntro", p.company_intro || p.intro || "");
    setVal("brainMarkets", Array.isArray(p.export_markets) ? p.export_markets.join("，") : p.export_markets || "");
    setVal("brainProducts", p.products_text || (Array.isArray(p.products) ? p.products.map(function (x) { return x.name || x; }).join("\n") : ""));
  }

  function collectForm() {
    var productsText = val("brainProducts");
    var products = productsText
      ? productsText.split(/\n+/).map(function (line) {
          return { name: line.trim() };
        }).filter(function (x) { return x.name; })
      : [];
    return {
      company_name: val("brainCompanyName"),
      brand_name: val("brainBrandName"),
      website: val("brainWebsite"),
      country: val("brainCountry"),
      company_intro: val("brainIntro"),
      export_markets: val("brainMarkets")
        .split(/[,，]/)
        .map(function (s) { return s.trim(); })
        .filter(Boolean),
      products: products,
      products_text: productsText
    };
  }

  async function load() {
    state.loading = true;
    showNotice("正在读取企业大脑…", "info");
    try {
      var json = await requestJson("/api/settings/business-profile");
      state.profile = (json && json.data) || {};
      fillForm(state.profile);
      showNotice("", "");
    } catch (e) {
      showNotice("读取失败：" + e.message, "error");
    } finally {
      state.loading = false;
    }
  }

  async function save() {
    if (state.saving) return;
    state.saving = true;
    var btn = document.getElementById("brainSave");
    if (btn) {
      btn.disabled = true;
      btn.textContent = "保存中…";
    }
    try {
      var body = Object.assign({}, state.profile, collectForm());
      var json = await requestJson("/api/settings/business-profile", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body)
      });
      state.profile = (json && json.data) || body;
      showNotice("已保存企业大脑", "success");
    } catch (e) {
      // some deployments use POST
      try {
        var body2 = Object.assign({}, state.profile, collectForm());
        var json2 = await requestJson("/api/settings/business-profile", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body2)
        });
        state.profile = (json2 && json2.data) || body2;
        showNotice("已保存企业大脑", "success");
      } catch (e2) {
        showNotice("保存失败：" + (e2.message || e.message), "error");
      }
    } finally {
      state.saving = false;
      if (btn) {
        btn.disabled = false;
        btn.textContent = "保存";
      }
    }
  }

  function bind() {
    var btn = document.getElementById("brainSave");
    if (btn) btn.onclick = save;
    var reload = document.getElementById("brainReload");
    if (reload) reload.onclick = load;
    window.addEventListener("tradeos:workspace-tab", function (ev) {
      if (ev.detail && ev.detail.tab === "brain") load();
    });
  }

  function boot() {
    bind();
    if (new URLSearchParams(location.search).get("tab") === "brain") load();
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
