window.TradeOSApp = window.TradeOSApp || {};

window.TradeOSApp.createWorkspaceModule = function createWorkspaceModule(ctx) {
  const module = {
    mailAuthLoading: false,
    mailAccounts: [],
    mailboxNotice: null,
    _mailboxNoticeTimer: null,

    taskDrawerVisible: false,
    taskDrawerLoading: false,
    selectedDrawerTask: null,

    async requestJson(url, options = {}) {
      const response = await fetch(url, {
        headers: {
          "Content-Type": "application/json",
          ...(options.headers || {})
        },
        ...options
      });

      const text = await response.text();
      let data = null;

      try {
        data = text ? JSON.parse(text) : null;
      } catch (error) {
        throw new Error(`接口返回不是合法 JSON：${url}`);
      }

      if (!response.ok) {
        throw new Error(
          data?.detail || data?.message || `请求失败：${response.status}`
        );
      }

      return data;
    },

    setMailboxNotice(text, type = "success") {
      module.mailboxNotice = {
        text,
        type
      };

      if (module._mailboxNoticeTimer) {
        clearTimeout(module._mailboxNoticeTimer);
      }

      module._mailboxNoticeTimer = setTimeout(() => {
        module.mailboxNotice = null;
      }, 3600);
    },

    async fetchActiveMailAccounts(showNotice = false) {
      try {
        const resp = await module.requestJson("/api/mail-accounts/active");
        module.mailAccounts = Array.isArray(resp?.data) ? resp.data : [];

        if (showNotice) {
          module.setMailboxNotice(
            module.mailAccounts.length
              ? `发件邮箱列表已刷新，当前已连接 ${module.mailAccounts.length} 个邮箱`
              : "当前还没有可用发件邮箱",
            module.mailAccounts.length ? "success" : "error"
          );
        }
      } catch (error) {
        console.error("加载发件邮箱失败：", error);
        module.mailAccounts = [];
        module.setMailboxNotice(error.message || "加载发件邮箱失败", "error");
      }
    },

    async connectGoogleMailbox() {
      if (module.mailAuthLoading) return;

      module.mailAuthLoading = true;

      try {
        const resp = await module.requestJson("/api/google/oauth/url");
        const authUrl = resp?.data?.auth_url;

        if (!authUrl) {
          throw new Error("未获取到 Google 授权链接");
        }

        const popup = window.open(
          authUrl,
          "google_mail_oauth",
          "width=680,height=760,menubar=no,toolbar=no,location=yes,status=no,scrollbars=yes,resizable=yes"
        );

        if (!popup) {
          throw new Error("浏览器拦截了弹窗，请允许当前站点打开弹窗");
        }

        module.setMailboxNotice("已拉起 Google 授权窗口，请在新窗口完成登录授权", "success");
      } catch (error) {
        console.error("拉起 Google 授权失败：", error);
        module.setMailboxNotice(error.message || "拉起 Google 授权失败", "error");
      } finally {
        module.mailAuthLoading = false;
      }
    },

    async handleGoogleOAuthMessage(event) {
      const data = event?.data || {};
      if (!data || typeof data !== "object") return;

      if (data.type === "google-oauth-success") {
        await module.fetchActiveMailAccounts(false);
        module.setMailboxNotice(`Gmail 授权成功：${data.email}`, "success");
      }

      if (data.type === "google-oauth-error") {
        module.setMailboxNotice(data.message || "Gmail 授权失败", "error");
      }
    },

    toggleTaskDrawer() {
      module.taskDrawerVisible = !module.taskDrawerVisible;
    },

    closeTaskDrawer() {
      module.taskDrawerVisible = false;
    },

    async selectTaskDrawerItem(task, customerDashboardModule) {
      module.selectedDrawerTask = task || null;

      if (!task?.id || !customerDashboardModule?.requestJson) return;

      try {
        const json = await customerDashboardModule.requestJson(`/api/agent/tasks/${task.id}`);
        if (json?.success && json?.data) {
          module.selectedDrawerTask = json.data;
        }
      } catch (error) {
        console.error("selectTaskDrawerItem error:", error);
      }
    },

    async refreshTaskDrawer(customerDashboardModule) {
      module.taskDrawerLoading = true;

      try {
        if (customerDashboardModule?.fetchTaskOverview) {
          await customerDashboardModule.fetchTaskOverview();
        }

        if (
          !module.selectedDrawerTask &&
          Array.isArray(customerDashboardModule?.runningDiscoveryTasks?.value) &&
          customerDashboardModule.runningDiscoveryTasks.value.length
        ) {
          module.selectedDrawerTask = customerDashboardModule.runningDiscoveryTasks.value[0];
        }

        if (module.selectedDrawerTask?.id) {
          await module.selectTaskDrawerItem(module.selectedDrawerTask, customerDashboardModule);
        }
      } catch (error) {
        console.error("refreshTaskDrawer error:", error);
      } finally {
        module.taskDrawerLoading = false;
      }
    }
  };

  return module;
};