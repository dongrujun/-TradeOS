/**
 * When TradeOS is mounted under /tradeos/ on ERP hosts, rewrite absolute /api paths.
 */
(function (global) {
  "use strict";
  var path = (global.location && global.location.pathname) || "";
  var base = "";
  if (path === "/tradeos" || path.indexOf("/tradeos/") === 0) {
    base = "/tradeos";
  }
  global.TradeOSPublicBase = base;

  global.tradeosUrl = function tradeosUrl(url) {
    var u = String(url || "");
    if (!base) return u;
    if (u.startsWith("/api/") || u === "/api" || u.startsWith("/health") || u.startsWith("/db-check")) {
      return base + u;
    }
    return u;
  };
})(window);
