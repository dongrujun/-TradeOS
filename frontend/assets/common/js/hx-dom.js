/**
 * HX TradeOS 轻量 DOM 工具（无框架）
 */
(function (global) {
  "use strict";

  function escapeHtml(value) {
    return String(value == null ? "" : value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function fmtDate(value, len) {
    if (!value) return "-";
    var s = String(value).replace("T", " ");
    return s.slice(0, typeof len === "number" ? len : 16);
  }

  function qs(sel, root) {
    return (root || document).querySelector(sel);
  }

  function qsa(sel, root) {
    return Array.prototype.slice.call((root || document).querySelectorAll(sel));
  }

  function on(el, event, handler, opts) {
    if (!el) return;
    el.addEventListener(event, handler, opts || false);
  }

  function setText(el, text) {
    if (el) el.textContent = text == null ? "" : String(text);
  }

  function setHtml(el, html) {
    if (el) el.innerHTML = html == null ? "" : String(html);
  }

  function show(el, visible) {
    if (!el) return;
    el.hidden = !visible;
  }

  function formatNumber(n) {
    var x = Number(n || 0);
    if (!isFinite(x)) return "0";
    return x.toLocaleString("zh-CN");
  }

  function formatPercent(n) {
    var x = Number(n || 0);
    if (!isFinite(x)) return "0%";
    return (x * (x <= 1 ? 100 : 1)).toFixed(1).replace(/\.0$/, "") + "%";
  }

  global.HxDom = {
    escapeHtml: escapeHtml,
    fmtDate: fmtDate,
    qs: qs,
    qsa: qsa,
    on: on,
    setText: setText,
    setHtml: setHtml,
    show: show,
    formatNumber: formatNumber,
    formatPercent: formatPercent
  };
})(window);
