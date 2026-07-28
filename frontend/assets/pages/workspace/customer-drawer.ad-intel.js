/**
 * [FILE ROLE NOTE] 客户详情抽屉脚本
 * 功能: 负责客户详情抽屉、推进总览、时间轴、快捷动作按钮、团队分配动作。
 * 调用方: customer-dashboard.js
 * 依赖: /api/customers/*、/api/outreach/tasks、/api/team/users
 */
window.TradeOSApp = window.TradeOSApp || {};

window.TradeOSApp.createCustomerDrawerModule = function createCustomerDrawerModule(ctx, dashboardModule) {
  const { ref, computed } = Vue;

  const drawerVisible = ref(false);
  const drawerMode = ref("view");
  const activeCustomer = ref(null);
  // CUSTOMER_AD_INTELLIGENCE_DRAWER_V1
  const customerAdIntel = ref(null);
  const customerAdIntelLoading = ref(false);
  const customerAdIntelError = ref("");

  const customerTradeBol = ref(null);
  const customerTradeBolLoading = ref(false);
  const customerTradeBolRunning = ref(false);
  const customerTradeBolError = ref("");


  const isSavingCustomer = ref(false);
  const isLoadingInsights = ref(false);
  const actionSaving = ref(false);

  const ownerDraft = ref("");
  const teamUsers = ref([]);

  const relatedTasks = ref([]);
  const timelineItems = ref([]);
  const recentEvents = ref([]);

  const customerForm = ref({
    id: null,
    company_name: "",
    contact_name: "",
    contact_role: "",
    email: "",
    phone: "",
    whatsapp: "",
    linkedin_url: "",
    website: "",
    industry: "",
    main_products: "",
    ai_summary: "",
    remark: ""
  });

  const requestJson = async (url, options = {}) => {
    const response = await fetch(url, options);
    const text = await response.text();

    let data = null;
    try {
      data = text ? JSON.parse(text) : null;
    } catch (error) {
      throw new Error(text || "接口返回不是合法 JSON");
    }

    if (!response.ok || data?.success === false) {
      throw new Error(
        data?.detail ||
          data?.message ||
          `请求失败：${response.status} ${response.statusText}`
      );
    }

    return data;
  };

  const getCurrentUserName = () => {
    return (
      ctx.currentUser?.display_name ||
      ctx.currentUser?.name ||
      ctx.currentUser?.username ||
      "当前用户"
    );
  };

  const getCurrentUserId = () => {
    return ctx.currentUser?.id || ctx.currentUser?.user_id || null;
  };

  const fetchTeamUsers = async () => {
    try {
      const json = await requestJson("/api/team/users");
      const users = Array.isArray(json?.data?.users) ? json.data.users : [];
      teamUsers.value = users.filter((item) => String(item.status || "active") === "active");
    } catch (error) {
      console.warn("fetchTeamUsers failed:", error);
      teamUsers.value = [];
    }
  };

  const ownerOptions = computed(() => {
    const fromTeam = teamUsers.value
      .map((item) => item.display_name || item.username)
      .filter(Boolean);

    const fromDashboard = Array.isArray(dashboardModule?.ownerOptions?.value)
      ? dashboardModule.ownerOptions.value
      : [];

    return Array.from(
      new Set([
        getCurrentUserName(),
        ...fromTeam,
        ...fromDashboard
      ].filter(Boolean))
    );
  });

  const findUserByName = (name) => {
    const normalized = String(name || "").trim();
    if (!normalized) return null;

    return teamUsers.value.find((item) => {
      return (
        String(item.display_name || "").trim() === normalized ||
        String(item.username || "").trim() === normalized ||
        String(item.name || "").trim() === normalized
      );
    }) || null;
  };

  const insightSummary = computed(() => {
    const tasks = relatedTasks.value;

    const taskCallCount = tasks.reduce((sum, item) => sum + Number(item.call_count || 0), 0);
    const taskWechatCount = tasks.reduce((sum, item) => sum + Number(item.wechat_count || 0), 0);

    const active = activeCustomer.value || {};

    return {
      totalTasks: tasks.length,
      draftCount: tasks.filter((item) => item.send_status === "draft").length,
      sentCount: tasks.filter((item) => item.send_status === "sent").length,
      replyCount: tasks.filter((item) => item.reply_status === "replied").length,
      openCount: tasks.reduce((sum, item) => sum + Number(item.open_count || 0), 0),
      maxOpenLevel: tasks.reduce((max, item) => Math.max(max, Number(item.open_level || 0)), 0),

      callCount: Math.max(taskCallCount, Number(active.call_count || 0)),
      wechatCount: Math.max(taskWechatCount, Number(active.wechat_count || 0)),

      lastOpenedAt: tasks.map((item) => item.last_opened_at).filter(Boolean).sort().slice(-1)[0] || "",
      lastCalledAt: active.last_called_at || tasks.map((item) => item.last_called_at).filter(Boolean).sort().slice(-1)[0] || "",
      lastWechatAt: active.last_wechat_at || tasks.map((item) => item.last_wechat_at).filter(Boolean).sort().slice(-1)[0] || "",
      lastTaskUpdatedAt: tasks.map((item) => item.updated_at).filter(Boolean).sort().slice(-1)[0] || ""
    };
  });

  const fillCustomerForm = (customer) => {
    customerForm.value = {
      id: customer?.id ?? null,
      company_name: customer?.company_name || "",
      contact_name: customer?.contact_name || "",
      contact_role: customer?.contact_role || "",
      email: customer?.email || "",
      phone: customer?.phone || "",
      whatsapp: customer?.whatsapp || "",
      linkedin_url: customer?.linkedin_url || "",
      website: customer?.website || "",
      industry: customer?.industry || "",
      main_products: customer?.main_products || "",
      ai_summary: customer?.ai_summary || "",
      remark: customer?.remark || ""
    };

    ownerDraft.value = customer?.owner_name || "";
  };

  const formatInteractionTitle = (interactionType) => {
    if (interactionType === "phone_call" || interactionType === "phone_called") return "已电话";
    if (interactionType === "wechat_added" || interactionType === "wechat_add") return "已加微信";
    if (interactionType === "customer_assigned") return "客户分配";
    if (interactionType === "customer_released") return "客户释放";
    return interactionType || "客户动作";
  };

  const buildTimeline = (taskEvents) => {
    const list = [];

    taskEvents.forEach((bundle) => {
      const task = bundle?.task || {};
      const emailEvents = Array.isArray(bundle?.email_events) ? bundle.email_events : [];
      const interactionEvents = Array.isArray(bundle?.interaction_events) ? bundle.interaction_events : [];

      if (task?.id) {
        list.push({
          time: task.updated_at || "",
          type: "task_snapshot",
          title: `任务 #${task.id} · ${task.send_status || "--"}`,
          desc: `${task.scene_key || "--"} / 打开 ${task.open_count || 0} 次 / 回复 ${task.reply_status || "none"}`
        });
      }

      emailEvents.forEach((eventItem) => {
        const type = eventItem?.event_type || "event";
        let title = type;
        if (type === "generated") title = `生成开发信 · 任务 #${task.id}`;
        if (type === "opened") title = `邮件被打开 · 任务 #${task.id}`;
        if (type === "sent") title = `邮件发送 · 任务 #${task.id}`;

        list.push({
          time: eventItem?.event_time || "",
          type,
          title,
          desc: `${eventItem?.event_source || "--"}${eventItem?.event_value ? " / " + eventItem.event_value : ""}`
        });
      });

      interactionEvents.forEach((eventItem) => {
        const interactionType = eventItem?.interaction_type || "interaction";
        list.push({
          time: eventItem?.created_at || "",
          type: interactionType,
          title: formatInteractionTitle(interactionType),
          desc:
            eventItem?.remark ||
            eventItem?.content ||
            eventItem?.result ||
            ""
        });
      });
    });

    return list
      .filter((item) => item.time || item.title)
      .sort((a, b) => new Date(b.time || 0) - new Date(a.time || 0));
  };

  const loadCustomerInsights = async (customerId) => {
    if (!customerId) {
      relatedTasks.value = [];
      timelineItems.value = [];
      return;
    }

    isLoadingInsights.value = true;

    try {
      const listJson = await requestJson(`/api/outreach/tasks?page=1&page_size=200`);
      const rawTasks = Array.isArray(listJson?.data?.items) ? listJson.data.items : [];
      const customerTasks = rawTasks.filter((item) => Number(item.customer_id) === Number(customerId));

      relatedTasks.value = customerTasks;

      const selectedTasks = customerTasks.slice(0, 8);
      const bundles = await Promise.all(
        selectedTasks.map(async (task) => {
          try {
            const eventJson = await requestJson(`/api/outreach/tasks/${task.id}/events`);
            return eventJson?.data || { task };
          } catch (error) {
            return { task, email_events: [], interaction_events: [] };
          }
        })
      );

      recentEvents.value = bundles;
      timelineItems.value = buildTimeline(bundles);
    } catch (error) {
      console.error("loadCustomerInsights error:", error);
      relatedTasks.value = [];
      timelineItems.value = [];
    } finally {
      isLoadingInsights.value = false;
    }
  };

  const getCustomerIntelWebsite = (customer = activeCustomer.value) => {
    const item = customer || {};
    const website = item.website || item.official_site_url || item.source_page_url || item.domain || "";
    if (!website) return "";
    if (website.startsWith("http://") || website.startsWith("https://")) return website;
    return `https://${website}`;
  };

  const normalizeAdIntelDate = (value) => {
    if (!value) return "-";
    return String(value).replace(" +00:00", "").replace("T", " ");
  };

  const adIntelBadgeClass = (strength) => {
    const s = String(strength || "");
    if (s.includes("高预算") || s.includes("强")) return "ad-intel-badge--hot";
    if (s.includes("持续") || s.includes("重点")) return "ad-intel-badge--good";
    if (s.includes("轻度") || s.includes("弱")) return "ad-intel-badge--soft";
    return "ad-intel-badge--empty";
  };

  const loadCustomerAdIntel = async (customer = activeCustomer.value) => {
    const item = customer || {};
    const website = getCustomerIntelWebsite(item);
    customerAdIntelError.value = "";

    if (!item.id && !website) {
      customerAdIntel.value = null;
    customerTradeBol.value = null;
    customerTradeBolError.value = "";
    customerTradeBolLoading.value = false;
    customerTradeBolRunning.value = false;
      customerAdIntelError.value = "该客户暂无客户ID和官网，无法读取广告背调。";
      return null;
    }

    customerAdIntelLoading.value = true;

    try {
      let data = null;

      // 第一优先级：按 customer_id 精准读取，避免同域名旧 report 串号
      if (item.id) {
        const customerResp = await requestJson(`/api/company-intelligence/customers/${item.id}/summary`);
        data = customerResp?.data || null;
      }

      // 第二优先级：没有 customer 绑定报告时，再按 website/domain 兜底
      if (!data && website) {
        const websiteResp = await requestJson(`/api/company-intelligence/website/summary?website=${encodeURIComponent(website)}`);
        data = websiteResp?.data || null;

        if (data) {
          data.match_mode = data.match_mode || "website_fallback";
        }
      }

      customerAdIntel.value = data;

      if (!customerAdIntel.value) {
        customerAdIntelError.value = "暂无该客户的广告背调结果，可点击刷新背调。";
      }

      return customerAdIntel.value;
    } catch (error) {
      console.error("loadCustomerAdIntel error:", error);
      customerAdIntel.value = null;
      customerAdIntelError.value = error?.message || "广告背调摘要读取失败";
      return null;
    } finally {
      customerAdIntelLoading.value = false;
    }
  };


  const normalizeTradeBolDate = (value) => {
    if (!value) return "-";
    return String(value).replace("T", " ").replace(/\.\d+Z?$/, "");
  };

  const tradeBolStatusText = (status) => {
    const map = {
      success: "已验证",
      no_data: "暂无提单",
      failed: "查询失败",
      pending: "待查询",
      running: "查询中",
      dry_run: "测试"
    };
    return map[status] || status || "未查询";
  };

  const getActiveCustomerId = (customer = null) => {
    return customer?.id || activeCustomer.value?.id || customerForm.value?.id || null;
  };

  const loadCustomerTradeBol = async (customer = null) => {
    const customerId = getActiveCustomerId(customer);
    customerTradeBol.value = null;
    customerTradeBolError.value = "";

    if (!customerId) return;

    console.log("[trade-bol] load summary customer_id =", customerId);
    customerTradeBolLoading.value = true;

    try {
      const json = await requestJson(`/api/trade-bol/customers/${customerId}/summary`);
      customerTradeBol.value = json?.data || null;
    } catch (error) {
      customerTradeBolError.value = error?.message || "美国提单数据读取失败";
      customerTradeBol.value = null;
    } finally {
      customerTradeBolLoading.value = false;
    }
  };

  const refreshCustomerTradeBol = async () => {
    const customerId = getActiveCustomerId();

    if (!customerId || customerTradeBolRunning.value) return;

    console.log("[trade-bol] run customer_id =", customerId);
    customerTradeBolRunning.value = true;
    customerTradeBolError.value = "";

    try {
      await requestJson(`/api/trade-bol/customers/${customerId}/run?max_items=5&dry_run=false`, {
        method: "POST"
      });

      await loadCustomerTradeBol(activeCustomer.value || customerForm.value);
    } catch (error) {
      customerTradeBolError.value = error?.message || "美国提单查询失败";
    } finally {
      customerTradeBolRunning.value = false;
      customerTradeBolLoading.value = false;
    }
  };

  const refreshCustomerAdIntel = async () => {
    const customer = activeCustomer.value || customerForm.value || {};
    const website = getCustomerIntelWebsite(customer);
    customerAdIntelError.value = "";

    if (!customer.id && !website) {
      customerAdIntelError.value = "该客户暂无客户ID和官网，无法执行广告背调。";
      return;
    }

    customerAdIntelLoading.value = true;

    try {
      if (customer.id) {
        await requestJson(`/api/company-intelligence/customers/${customer.id}/refresh`, {
          method: "POST",
          headers: {
            "Content-Type": "application/json"
          }
        });
      } else {
        await requestJson("/api/company-intelligence/website/refresh", {
          method: "POST",
          headers: {
            "Content-Type": "application/json"
          },
          body: JSON.stringify({
            website,
            include_customs: false
          })
        });
      }

      await loadCustomerAdIntel(customer);
      await loadCustomerTradeBol(customer);
      loadCustomerTradeBol(customer);
      await loadCustomerTradeBol(customer);
      loadCustomerTradeBol(customer);
    } catch (error) {
      console.error("refreshCustomerAdIntel error:", error);
      customerAdIntelError.value = error?.message || "广告背调刷新失败";
    } finally {
      customerAdIntelLoading.value = false;
    }
  };

  const openCustomerDrawer = async (customer, mode = "view") => {
    activeCustomer.value = customer;
    drawerMode.value = mode;
    customerAdIntel.value = null;
    customerAdIntelError.value = "";
    loadCustomerAdIntel(customer);
      loadCustomerTradeBol(customer);
    fillCustomerForm(customer);
    drawerVisible.value = true;
    document.body.classList.add("drawer-open");

    await fetchTeamUsers();
    await loadCustomerInsights(customer?.id);
  };

  const closeCustomerDrawer = () => {
    drawerVisible.value = false;
    activeCustomer.value = null;
    relatedTasks.value = [];
    timelineItems.value = [];
    document.body.classList.remove("drawer-open");
  };

  const viewCustomerDetail = async (customer) => {
    await openCustomerDrawer(customer, "view");
  };

  const startEditCustomer = async (customer) => {
    await openCustomerDrawer(customer, "edit");
  };

  const syncCustomerToDashboard = (payload) => {
    if (!dashboardModule || !dashboardModule.customers || !dashboardModule.customers.value) {
      return;
    }

    const list = dashboardModule.customers.value;
    const index = list.findIndex((item) => Number(item.id) === Number(payload.id));

    if (index === -1) return;

    const merged = {
      ...list[index],
      ...payload
    };

    list[index] = merged;
    activeCustomer.value = merged;
    fillCustomerForm(merged);
  };

  const refreshDashboardCustomers = async () => {
    if (dashboardModule && typeof dashboardModule.fetchCustomers === "function") {
      await dashboardModule.fetchCustomers();
    }
  };

  const saveCustomerContact = async () => {
    if (!customerForm.value.id) {
      alert("客户信息异常，无法保存");
      return false;
    }

    isSavingCustomer.value = true;

    const payload = {
      id: customerForm.value.id,
      contact_name: customerForm.value.contact_name || "",
      contact_role: customerForm.value.contact_role || "",
      email: customerForm.value.email || "",
      phone: customerForm.value.phone || "",
      whatsapp: customerForm.value.whatsapp || "",
      linkedin_url: customerForm.value.linkedin_url || "",
      website: customerForm.value.website || "",
      main_products: customerForm.value.main_products || "",
      ai_summary: customerForm.value.ai_summary || "",
      remark: customerForm.value.remark || ""
    };

    try {
      await requestJson(`/api/customers/${customerForm.value.id}`, {
        method: "PUT",
        headers: {
          "Content-Type": "application/json"
        },
        body: JSON.stringify(payload)
      });

      const merged = {
        ...(activeCustomer.value || {}),
        ...customerForm.value,
        owner_name: ownerDraft.value || activeCustomer.value?.owner_name || ""
      };

      syncCustomerToDashboard(merged);
      activeCustomer.value = merged;
      drawerMode.value = "view";
      alert("联系人信息已保存");
      return true;
    } catch (error) {
      alert(`保存失败：${error?.message || "接口暂不可用"}`);
      throw error;
    } finally {
      isSavingCustomer.value = false;
    }
  };

  const saveAndGenerateDraft = async () => {
    const saved = await saveCustomerContact();

    if (
      saved &&
      activeCustomer.value?.id &&
      dashboardModule &&
      typeof dashboardModule.generateDraftForCustomer === "function"
    ) {
      await dashboardModule.generateDraftForCustomer({
        ...activeCustomer.value,
        ...customerForm.value
      });
      await loadCustomerInsights(activeCustomer.value.id);
    }
  };

  const applyOwnerDraft = async () => {
    if (!activeCustomer.value?.id) return;
    if (actionSaving.value) return;

    const nextOwnerName = String(ownerDraft.value || "").trim();

    actionSaving.value = true;

    try {
      if (!nextOwnerName) {
        await requestJson(`/api/customers/${activeCustomer.value.id}/actions/release`, {
          method: "POST",
          headers: {
            "Content-Type": "application/json"
          },
          body: JSON.stringify({
            reason: "前端释放客户",
            remark: "客户从抽屉操作释放回公海",
            sync_tasks: true
          })
        });

        const merged = {
          ...activeCustomer.value,
          owner_id: "",
          owner_name: "",
          assign_status: "released",
          transferable: 1
        };

        syncCustomerToDashboard(merged);
        activeCustomer.value = merged;
        ownerDraft.value = "";

        await refreshDashboardCustomers();
        alert("客户已释放回公海");
        return;
      }

      const user = findUserByName(nextOwnerName);

      await requestJson(`/api/customers/${activeCustomer.value.id}/actions/assign`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json"
        },
        body: JSON.stringify({
          to_user_id: user?.id || null,
          to_user_name: nextOwnerName,
          assign_type: "transfer",
          reason: "前端分配客户",
          remark: `客户分配给 ${nextOwnerName}`,
          sync_tasks: true
        })
      });

      const merged = {
        ...activeCustomer.value,
        owner_id: user?.id || activeCustomer.value.owner_id || "",
        owner_name: nextOwnerName,
        assign_status: "assigned",
        transferable: 0
      };

      syncCustomerToDashboard(merged);
      activeCustomer.value = merged;
      ownerDraft.value = nextOwnerName;

      await refreshDashboardCustomers();
      alert(`负责人已更新为：${nextOwnerName}`);
    } catch (error) {
      console.error("applyOwnerDraft failed:", error);
      alert(`负责人更新失败：${error?.message || "接口暂不可用"}`);
    } finally {
      actionSaving.value = false;
    }
  };

  const markPhoneCalled = async () => {
    if (!activeCustomer.value?.id) return;
    if (actionSaving.value) return;

    const remark = window.prompt("请输入电话记录备注", "已电话沟通");
    if (remark === null) return;

    actionSaving.value = true;

    try {
      await requestJson(`/api/customers/${activeCustomer.value.id}/actions/phone-call`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json"
        },
        body: JSON.stringify({
          result: "connected",
          remark: remark || "已电话沟通",
          duration_seconds: null,
          can_reassign: false
        })
      });

      const merged = {
        ...activeCustomer.value,
        has_called: true,
        call_count: Math.max(1, Number(activeCustomer.value.call_count || 0) + 1),
        last_called_at: new Date().toISOString().slice(0, 19).replace("T", " "),
        last_phone_result: "connected"
      };

      syncCustomerToDashboard(merged);
      activeCustomer.value = merged;

      await loadCustomerInsights(activeCustomer.value.id);
      await refreshDashboardCustomers();

      alert("电话记录已保存");
    } catch (error) {
      console.error("markPhoneCalled failed:", error);
      alert(`电话记录失败：${error?.message || "接口暂不可用"}`);
    } finally {
      actionSaving.value = false;
    }
  };

  const markWechatAdded = async () => {
    if (!activeCustomer.value?.id) return;
    if (actionSaving.value) return;

    const remark = window.prompt("请输入微信记录备注", "已添加微信");
    if (remark === null) return;

    actionSaving.value = true;

    try {
      await requestJson(`/api/customers/${activeCustomer.value.id}/actions/wechat-add`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json"
        },
        body: JSON.stringify({
          result: "added",
          remark: remark || "已添加微信"
        })
      });

      const merged = {
        ...activeCustomer.value,
        has_wechat_added: true,
        wechat_count: Math.max(1, Number(activeCustomer.value.wechat_count || 0) + 1),
        last_wechat_at: new Date().toISOString().slice(0, 19).replace("T", " "),
        last_wechat_result: "added"
      };

      syncCustomerToDashboard(merged);
      activeCustomer.value = merged;

      await loadCustomerInsights(activeCustomer.value.id);
      await refreshDashboardCustomers();

      alert("微信记录已保存");
    } catch (error) {
      console.error("markWechatAdded failed:", error);
      alert(`微信记录失败：${error?.message || "接口暂不可用"}`);
    } finally {
      actionSaving.value = false;
    }
  };

  const releaseCustomerFromDrawer = async () => {
    if (!activeCustomer.value?.id) return;
    if (actionSaving.value) return;

    if (!window.confirm("确认释放这个客户回公海吗？")) return;

    actionSaving.value = true;

    try {
      await requestJson(`/api/customers/${activeCustomer.value.id}/actions/release`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json"
        },
        body: JSON.stringify({
          reason: "前端释放客户",
          remark: "客户从抽屉释放回公海",
          sync_tasks: true
        })
      });

      const merged = {
        ...activeCustomer.value,
        owner_id: "",
        owner_name: "",
        assign_status: "released",
        transferable: 1
      };

      syncCustomerToDashboard(merged);
      activeCustomer.value = merged;
      ownerDraft.value = "";

      await refreshDashboardCustomers();

      alert("客户已释放回公海");
    } catch (error) {
      console.error("releaseCustomerFromDrawer failed:", error);
      alert(`释放失败：${error?.message || "接口暂不可用"}`);
    } finally {
      actionSaving.value = false;
    }
  };

  const copyField = async (value, label) => {
    if (!value) return;
    try {
      await navigator.clipboard.writeText(value);
      alert(`${label}已复制`);
    } catch (error) {
      alert(`${label}复制失败`);
    }
  };

  const openWebsite = () => {
    const url = customerForm.value.website;
    if (!url) return;
    const full = /^https?:\/\//i.test(url) ? url : `https://${url}`;
    window.open(full, "_blank");
  };

  window.TradeOSApp.customerDrawerApi = {
    openCustomerDrawer,
    closeCustomerDrawer,
    viewCustomerDetail,
    startEditCustomer
  };

  return {
    drawerVisible,
    customerAdIntel,
    customerAdIntelLoading,
    customerAdIntelError,
    customerTradeBol,
    customerTradeBolLoading,
    customerTradeBolRunning,
    customerTradeBolError,
    loadCustomerAdIntel,
    refreshCustomerAdIntel,
    refreshCustomerTradeBol,
    loadCustomerTradeBol,
    normalizeTradeBolDate,
    tradeBolStatusText,
    adIntelBadgeClass,
    normalizeAdIntelDate,
    drawerMode,
    activeCustomer,
    customerForm,
    isSavingCustomer,
    isLoadingInsights,
    actionSaving,
    ownerDraft,
    ownerOptions,
    teamUsers,
    relatedTasks,
    timelineItems,
    insightSummary,

    openCustomerDrawer,
    closeCustomerDrawer,
    viewCustomerDetail,
    startEditCustomer,
    saveCustomerContact,
    saveAndGenerateDraft,
    applyOwnerDraft,
    markPhoneCalled,
    markWechatAdded,
    releaseCustomerFromDrawer,
    copyField,
    openWebsite
  };
};
