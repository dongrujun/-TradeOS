const { createApp, reactive, toRefs, onMounted, onUnmounted, watch } = Vue;

createApp({
  setup() {
    const baseState = reactive(window.TradeOSApp.createBaseState());

    const entryModule = window.TradeOSApp.createEntryModule(baseState);
    const loginModule = window.TradeOSApp.createLoginModule(baseState);

    const workspaceModule = reactive(window.TradeOSApp.createWorkspaceModule(baseState));
    const businessBrainModule = reactive(window.TradeOSApp.createBusinessBrainModule(baseState));
    const customerDashboardModule = window.TradeOSApp.createCustomerDashboardModule(baseState);
    const customerDrawerModule = window.TradeOSApp.createCustomerDrawerModule(
      baseState,
      customerDashboardModule
    );

    const agentRawModule = window.TradeOSApp.createAgentPanelModule(customerDashboardModule);
    const forceStopCurrentTask = async function forceStopCurrentTask() {
      try {
        if (agentRawModule && typeof agentRawModule.forceStopCurrentTask === "function") {
          return await agentRawModule.forceStopCurrentTask();
        }

        const taskRef = agentRawModule && agentRawModule.currentTask;
        const task = taskRef && taskRef.value ? taskRef.value : (taskRef || {});
        const taskId = task.id || task.task_id || null;

        if (taskId) {
          try {
            await fetch(`/api/agent/tasks/${taskId}/force-fail`, {
              method: "POST"
            });
          } catch (error) {
            console.warn("[forceStopCurrentTask] backend force-fail failed:", error);
          }
        }

        Object.keys(localStorage)
          .filter(function(k) {
            const x = String(k || "").toLowerCase();
            return (x.includes("agent") || x.includes("task")) && k !== "tradeos_session_v1";
          })
          .forEach(function(k) {
            localStorage.removeItem(k);
          });

        window.location.reload();
      } catch (error) {
        console.error("[forceStopCurrentTask] fallback failed:", error);
        window.location.reload();
      }
    };

    const agentState = agentRawModule.state;

    const handleGoogleMailboxMessage = async (event) => {
      if (typeof workspaceModule.handleGoogleOAuthMessage === "function") {
        await workspaceModule.handleGoogleOAuthMessage(event);
      }
    };

    // TradeOS Phase 5 workspace navigation
    const WORKSPACE_TABS = new Set(["agent", "dashboard", "crm", "brain"]);

    const syncWorkspaceUrl = (tab) => {
      if (!WORKSPACE_TABS.has(tab)) return;
      const url = new URL(window.location.href);
      url.searchParams.set("stage", "workspace");
      url.searchParams.set("tab", tab);
      window.history.replaceState({}, "", url.pathname + url.search + url.hash);
    };

    const activateCRMIfNeeded = (tab) => {
      if (tab !== "crm") return;
      window.requestAnimationFrame(() => {
        window.dispatchEvent(new CustomEvent("tradeos:crm-activate"));
      });
    };

    const activateBrainIfNeeded = (tab) => {
      if (tab !== "brain") return;
      window.requestAnimationFrame(() => {
        businessBrainModule.loadBusinessBrain();
      });
    };

    const handleWorkspaceTabNavigation = (event) => {
      const tab = String(event?.detail?.tab || "");
      if (!WORKSPACE_TABS.has(tab)) return;
      baseState.pageStage = "workspace";
      baseState.activeTab = tab;
      syncWorkspaceUrl(tab);
      activateCRMIfNeeded(tab);
      activateBrainIfNeeded(tab);
    };
    // /TradeOS Phase 5 workspace navigation

    const applyInitialPageGuard = () => {
      const params = new URLSearchParams(window.location.search);
      const stageParam = params.get("stage");
      const tabParam = params.get("tab");

      if (tabParam) {
        baseState.activeTab = tabParam;
      }

      if (baseState.isAuthenticated) {
        if (stageParam === "entry") {
          baseState.pageStage = "entry";
          return;
        }

        if (stageParam === "login") {
          baseState.pageStage = "login";
          return;
        }

        baseState.pageStage = "workspace";
        return;
      }

      if (stageParam === "workspace") {
        window.TradeOSApp.setRedirectAfterLogin(baseState, {
          pageStage: "workspace",
          activeTab: tabParam || baseState.activeTab || "agent"
        });
        baseState.pageStage = "login";
        return;
      }

      if (stageParam === "login") {
        baseState.pageStage = "login";
        return;
      }

      baseState.pageStage = "entry";
    };

    watch(
      () => ({
        activeTab: baseState.activeTab,
        pageStage: baseState.pageStage
      }),
      () => {
        window.TradeOSApp.saveUiState(baseState);
        if (baseState.pageStage === "workspace" && WORKSPACE_TABS.has(baseState.activeTab)) {
          syncWorkspaceUrl(baseState.activeTab);
          activateCRMIfNeeded(baseState.activeTab);
          activateBrainIfNeeded(baseState.activeTab);
        }
      },
      { deep: true }
    );

    watch(
      () => ({
        currentUser: baseState.currentUser,
        isAuthenticated: baseState.isAuthenticated,
        authToken: baseState.authToken
      }),
      () => {
        if (baseState.isAuthenticated) {
          window.TradeOSApp.saveSession(baseState);
        }
      },
      { deep: true }
    );

    onMounted(async () => {
      window.TradeOSApp.restoreUiState(baseState);
      window.TradeOSApp.restoreSession(baseState);
      applyInitialPageGuard();

      if (baseState.isAuthenticated) {
        if (typeof agentRawModule.scrollChatToBottom === "function") {
          await agentRawModule.scrollChatToBottom();
        }

        if (typeof customerDashboardModule.fetchCustomers === "function") {
          await customerDashboardModule.fetchCustomers();
        }

        if (typeof customerDashboardModule.fetchTaskOverview === "function") {
          await customerDashboardModule.fetchTaskOverview();
        }

        if (typeof workspaceModule.fetchActiveMailAccounts === "function") {
          await workspaceModule.fetchActiveMailAccounts(false);
        }
      }

      window.addEventListener("message", handleGoogleMailboxMessage);
      window.addEventListener("tradeos:navigate-tab", handleWorkspaceTabNavigation);
      activateCRMIfNeeded(baseState.activeTab);
      activateBrainIfNeeded(baseState.activeTab);
    });

    onUnmounted(() => {
      window.removeEventListener("message", handleGoogleMailboxMessage);
      window.removeEventListener("tradeos:navigate-tab", handleWorkspaceTabNavigation);
    });

    return {
      forceStopCurrentTask,
      ...toRefs(workspaceModule),
      ...toRefs(businessBrainModule),
      ...toRefs(baseState),
      ...toRefs(agentState),

      ...entryModule,
      ...loginModule,
      ...customerDashboardModule,
      ...customerDrawerModule,

      sendMessage: agentRawModule.sendMessage,
      scrollChatToBottom: agentRawModule.scrollChatToBottom,
      connectGoogleMailbox: workspaceModule.connectGoogleMailbox,
      fetchActiveMailAccounts: workspaceModule.fetchActiveMailAccounts,
      handleGoogleOAuthMessage: workspaceModule.handleGoogleOAuthMessage,
      setMailboxNotice: workspaceModule.setMailboxNotice,

      logout: () => window.TradeOSApp.logout(baseState),

      goTaskCenter: () => window.TradeOSApp.goTaskCenter(),
      goDashboardPage: () => window.TradeOSApp.goDashboardPage(),
      goAgentWorkspace: () => window.TradeOSApp.goWorkspace("agent")
    };
  }
}).mount("#app");