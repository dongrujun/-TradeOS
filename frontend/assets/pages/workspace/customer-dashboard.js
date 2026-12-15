/**
 * 已迁移：原 Vue Composition API 客户资产模块。
 * 现用 panel-customers.js（原生）。
 */
window.TradeOSApp = window.TradeOSApp || {};
window.TradeOSApp.createCustomerDashboardModule = function () {
  console.info("[HX TradeOS] customer-dashboard.js deprecated → panel-customers.js");
  return {
    fetchCustomers: function () {},
    fetchTaskOverview: function () {},
    refreshDashboardContext: function () {},
    syncTaskOverviewPolling: function () {},
    startTaskOverviewPolling: function () {},
    stopTaskOverviewPolling: function () {},
    fetchOwnerOptions: function () {}
  };
};
