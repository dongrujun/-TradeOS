/**
 * 已迁移：原 Vue business-brain。
 * 现用 workspace-vanilla.js 企业大脑面板。
 */
window.TradeOSApp = window.TradeOSApp || {};
window.TradeOSApp.createBusinessBrainModule = function () {
  console.info("[HX TradeOS] business-brain.js deprecated");
  return { loadBusinessBrain: function () {}, brainNotice: "", brainLoading: false };
};
