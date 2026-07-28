window.TradeOSApp = window.TradeOSApp || {};

window.TradeOSApp.createEntryModule = function createEntryModule(ctx) {
  return {
    goToLogin() {
      window.TradeOSApp.goToLoginWithRedirect(ctx, {
        pageStage: "workspace",
        activeTab: "agent"
      });
    },

    goToWorkspaceDirectly() {
      if (ctx.isAuthenticated) {
        window.TradeOSApp.enterWorkspace(ctx, {
          activeTab: ctx.activeTab || "agent"
        });
        return;
      }

      window.TradeOSApp.goToLoginWithRedirect(ctx, {
        pageStage: "workspace",
        activeTab: "agent"
      });
    },

    backToEntry() {
      ctx.pageStage = "entry";
    }
  };
};