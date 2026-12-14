/**
 * 已迁移：原 Vue agent-panel。
 * 现用 workspace-vanilla.js
 */
window.TradeOSApp = window.TradeOSApp || {};
window.TradeOSApp.createAgentPanelModule = function () {
  console.info("[HX TradeOS] agent-panel.js deprecated");
  return { state: {}, sendMessage: function () {}, scrollChatToBottom: function () {} };
};
