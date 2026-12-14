/**
 * [FILE ROLE NOTE] 客户资产中台主脚本
 * 功能: 负责客户池渲染、筛选、分页、批量操作、负责人分配等。资产中台打不开时优先查它。
 * 调用方: index.html 内的客户资产中台区域
 * 依赖: 调用 /api/customers/*、customer-drawer、store
 * 删除建议: 不能删；客户资产中台会直接失效
 */
window.TradeOSApp = window.TradeOSApp || {};

window.TradeOSApp.createCustomerDashboardModule = function createCustomerDashboardModule(ctx) {
  const { ref, computed } = Vue;

  const customers = ref([]);
  const totalCustomers = ref(0);
  const todayCount = ref(0);
  const dailyGroupsData = ref([]);

  const isLoading = ref(false);
  const searchKeyword = ref("");
  const selectedCustomerIds = ref([]);
  const activeDateGroup = ref("");
  const isGeneratingDrafts = ref(false);
  const deletingCustomerId = ref(null);

  const draftBatchProgress = ref({
    running: false,
    total: 0,
    done: 0,
    success: 0,
    failed: 0,
    currentCustomerName: "",
    results: []
  });

  const taskOverview = ref({
    total: 0,
    queued: 0,
    running: 0,
    success: 0,
    failed: 0
  });

  const runningDiscoveryTasks = ref([]);
  const recentDiscoveryTasks = ref([]);
  const taskOverviewLoading = ref(false);
  const taskDeleteLoadingId = ref(null);
  const taskRetryLoadingId = ref(null);
  const quickTagLoadingKey = ref("");
  const ownerScope = ref("all");
  const filterHasEmail = ref("");
  const filterDraftLevel = ref("");
  const filterOpenLevel = ref("");
  const filterHasCalled = ref("");
  const filterHasWechat = ref("");

  const OWNER_OPTIONS_KEY = "tradeos_owner_directory_v1";
  const ownerDirectory = ref([]);

  let taskOverviewTimer = null;
  let lastSuccessSignature = "";

  const CUSTOMER_LIST_API = "/api/customers/list";
  const CUSTOMER_DAILY_GROUPS_API = "/api/customers/daily-groups";
  const CUSTOMER_DELETE_API = "/api/customers";
  const PLANNER_RUN_API = "/api/outreach/tasks/planner-run";

  const DISCOVERY_TASK_SUMMARY_API = "/api/agent/tasks/summary";
  const DISCOVERY_TASK_LIST_API = "/api/agent/tasks";

  const getCurrentSessionForRequest = () => {
    try {
      const raw = localStorage.getItem("tradeos_session_v1");
      if (!raw) return null;
      const session = JSON.parse(raw);
      return session && typeof session === "object" ? session : null;
    } catch (error) {
      console.warn("read session failed:", error);
      return null;
    }
  };

  const buildAuthHeaders = (options = {}) => {
    const headers = new Headers(options.headers || {});
    const session = getCurrentSessionForRequest();

    const token = session?.authToken || "";
    const currentUser = session?.currentUser || {};
    const userId = currentUser.id || currentUser.user_id || "";
    const userName = currentUser.display_name || currentUser.name || currentUser.username || "";

    if (token && !headers.has("Authorization")) {
      headers.set("Authorization", `Bearer ${token}`);
    }

    if (userId && !headers.has("X-User-Id")) {
      headers.set("X-User-Id", String(userId));
    }

    if (userName && !headers.has("X-User-Name")) {
      headers.set("X-User-Name", encodeURIComponent(String(userName)));
    }

    return headers;
  };

  const requestJson = async (url, options = {}) => {
    const nextOptions = {
      ...options,
      headers: buildAuthHeaders(options)
    };

    const response = await fetch(url, nextOptions);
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


  const showToast = (message) => {
    alert(message);
  };

  const showErrorToast = (message) => {
    alert(message);
  };

  const getCurrentUserName = () => {
    return (
      ctx?.currentUser?.name ||
      ctx?.currentUser?.username ||
      ctx?.currentUser?.email ||
      "我"
    );
  };

  const readOwnerDirectory = () => {
    try {
      const raw = localStorage.getItem(OWNER_OPTIONS_KEY);
      const parsed = raw ? JSON.parse(raw) : [];
      if (Array.isArray(parsed) && parsed.length) {
        return parsed;
      }
    } catch (error) {
      // ignore
    }
    return [getCurrentUserName(), "业务A", "业务B"];
  };

  const writeOwnerDirectory = (list) => {
    const next = Array.from(new Set((Array.isArray(list) ? list : []).map((x) => String(x || "").trim()).filter(Boolean)));
    localStorage.setItem(OWNER_OPTIONS_KEY, JSON.stringify(next));
    ownerDirectory.value = next;
  };

  const fetchOwnerOptions = async () => {
    try {
      const json = await requestJson('/api/customers/owner-options');
      const owners = Array.isArray(json?.data?.owners) ? json.data.owners : [];
      writeOwnerDirectory([getCurrentUserName(), ...owners]);
    } catch (error) {
      ownerDirectory.value = readOwnerDirectory();
    }
  };

  const assignOwnerToCustomer = async (customerId, ownerName) => {
    const normalized = String(ownerName || '').trim();
    const json = await requestJson('/api/customers/assign-owner', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        customer_ids: [customerId],
        owner_name: normalized || null,
        assigned_by: getCurrentUserName(),
        sync_tasks: true
      })
    });
    await fetchOwnerOptions();
    return { owner_name: normalized, updated_at: new Date().toISOString(), raw: json?.data || null };
  };

  const normalizeTags = (tags) => {
    if (Array.isArray(tags)) return tags;
    if (!tags) return [];
    if (typeof tags === "string") {
      try {
        const parsed = JSON.parse(tags);
        return (Array.isArray(parsed) ? parsed : [tags]).map((x) => String(x || "").trim()).filter((x) => x && x !== "null" && x !== "undefined");
      } catch (error) {
        return tags
          .split(/[，,]/)
          .map((x) => x.trim())
          .filter((x) => x && x !== "null" && x !== "undefined");
      }
    }
    return [];
  };

  const normalizeDate = (value) => {
    if (!value) return "";
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return "";
    return date.toISOString().slice(0, 10);
  };

  const normalizeCustomer = (customer) => {
    return {
      ...customer,
      id: customer?.id ?? null,
      tags: normalizeTags(customer?.tags),
      company_name: customer?.company_name || "",
      industry: customer?.industry || "",
      main_products: customer?.main_products || "",
      contact_name: customer?.contact_name || "",
      contact_role: customer?.contact_role || "",
      phone: customer?.phone || "",
      email: customer?.email || "",
      whatsapp: customer?.whatsapp || "",
      linkedin_url: customer?.linkedin_url || "",
      ai_summary: customer?.ai_summary || "",
      website: customer?.website || "",
      discovery_task_id: customer?.discovery_task_id || null,
      discovery_task_keyword: customer?.discovery_task_keyword || "",
      discovery_task_user_id: customer?.discovery_task_user_id || null,
      discovery_task_user_name: customer?.discovery_task_user_name || "",
      score: Number(customer?.score || 0),
      status: customer?.status || "new",
      priority: customer?.priority || "normal",
      remark: customer?.remark || "",
      created_at: customer?.created_at || "",
      updated_at: customer?.updated_at || "",
      discovered_at: customer?.discovered_at || customer?.created_at || "",
      group_date: normalizeDate(customer?.discovered_at || customer?.created_at),
      email_draft_count: Number(customer?.email_draft_count || 0),
      email_sent_count: Number(customer?.email_sent_count || 0),
      reply_count: Number(customer?.reply_count || 0),
      open_count_total: Number(customer?.open_count_total || 0),
      open_level: Number(customer?.open_level || 0),
      call_count: Number(customer?.call_count || 0),
      wechat_count: Number(customer?.wechat_count || 0),
      has_called: Boolean(customer?.has_called),
      has_wechat_added: Boolean(customer?.has_wechat_added),
      last_opened_at: customer?.last_opened_at || "",
      last_called_at: customer?.last_called_at || "",
      last_wechat_at: customer?.last_wechat_at || "",
      last_task_updated_at: customer?.last_task_updated_at || "",
      draft_level: customer?.draft_level || "none",
      owner_name: customer?.owner_name || "",
      owner_updated_at: customer?.assigned_at || customer?.owner_updated_at || ""
    };
  };

  const dailyGroups = computed(() => dailyGroupsData.value);

  const currentGroupCustomers = computed(() => customers.value);

  const filteredCustomers = computed(() => {
    const keyword = searchKeyword.value.trim().toLowerCase();
    const baseList = currentGroupCustomers.value;
    const currentUserName = getCurrentUserName();

    return baseList.filter((customer) => {
      const haystack = [
        customer.company_name,
        customer.industry,
        customer.main_products,
        customer.contact_name,
        customer.contact_role,
        customer.phone,
        customer.email,
        customer.ai_summary,
        customer.website,
        customer.whatsapp,
        customer.linkedin_url,
        customer.owner_name,
        ...(customer.tags || [])
      ]
        .join(" ")
        .toLowerCase();

      const matchKeyword = keyword ? haystack.includes(keyword) : true;
      const matchHasEmail = filterHasEmail.value === "" ? true : (filterHasEmail.value === "1" ? !!customer.email : !customer.email);
      const matchDraftLevel = filterDraftLevel.value === "" ? true : customer.draft_level === filterDraftLevel.value;
      const matchOpenLevel = filterOpenLevel.value === "" ? true : Number(customer.open_level || 0) === Number(filterOpenLevel.value);
      const matchHasCalled = filterHasCalled.value === "" ? true : (filterHasCalled.value === "1" ? Number(customer.call_count || 0) > 0 || customer.has_called : Number(customer.call_count || 0) === 0 && !customer.has_called);
      const matchHasWechat = filterHasWechat.value === "" ? true : (filterHasWechat.value === "1" ? Number(customer.wechat_count || 0) > 0 || customer.has_wechat_added : Number(customer.wechat_count || 0) === 0 && !customer.has_wechat_added);
      const matchOwnerScope = ownerScope.value === "all"
        ? true
        : ownerScope.value === "mine"
          ? (customer.owner_name || "") === currentUserName
          : ownerScope.value === "unassigned"
            ? !customer.owner_name
            : true;

      return matchKeyword && matchHasEmail && matchDraftLevel && matchOpenLevel && matchHasCalled && matchHasWechat && matchOwnerScope;
    });
  });

  const isAllSelected = computed(() => {
    if (!filteredCustomers.value.length) return false;
    return filteredCustomers.value.every((customer) =>
      selectedCustomerIds.value.includes(customer.id)
    );
  });

  const selectedCount = computed(() => selectedCustomerIds.value.length);

  const selectedCustomers = computed(() => {
    const idSet = new Set(selectedCustomerIds.value);
    return customers.value.filter((item) => idSet.has(item.id));
  });

  const ownerOptions = computed(() => {
    const dynamic = customers.value.map((item) => item.owner_name).filter(Boolean);
    return Array.from(new Set([getCurrentUserName(), ...ownerDirectory.value, ...dynamic]));
  });

  const formatFolderDate = (date) => {
    if (date === "" || date === null || date === undefined) return "全部客户";
    if (date === "未分组") return "未分组客户";
    return date;
  };

  const fetchDailyGroups = async () => {
    try {
      const json = await requestJson(CUSTOMER_DAILY_GROUPS_API);
      const data = json?.data || {};

      const groups = Array.isArray(data.groups) ? data.groups : [];
      totalCustomers.value = Number(data.total || 0);
      todayCount.value = Number(data.today_count || 0);

      if (groups.length > 0) {
        dailyGroupsData.value = groups;
        if (!activeDateGroup.value) {
          activeDateGroup.value = groups[0].date;
        }
        return;
      }

      // 分组接口为空时，兜底走客户列表
      const fallbackJson = await requestJson(`${CUSTOMER_LIST_API}?page=1&page_size=1`);
      const fallbackTotal = Number(fallbackJson?.data?.total || 0);

      if (fallbackTotal > 0) {
        totalCustomers.value = Math.max(totalCustomers.value, fallbackTotal);
        dailyGroupsData.value = [
          {
            date: "",
            count: fallbackTotal
          }
        ];
        activeDateGroup.value = "";
        return;
      }

      dailyGroupsData.value = [];
      activeDateGroup.value = "";
    } catch (error) {
      console.warn("fetchDailyGroups failed, fallback to all customers:", error);

      try {
        const fallbackJson = await requestJson(`${CUSTOMER_LIST_API}?page=1&page_size=1`);
        const fallbackTotal = Number(fallbackJson?.data?.total || 0);

        if (fallbackTotal > 0) {
          totalCustomers.value = Math.max(totalCustomers.value, fallbackTotal);
          dailyGroupsData.value = [
            {
              date: "",
              count: fallbackTotal
            }
          ];
          activeDateGroup.value = "";
          return;
        }
      } catch (innerError) {
        console.warn("fetchDailyGroups fallback failed:", innerError);
      }

      dailyGroupsData.value = [];
      activeDateGroup.value = "";
    }
  };

  const fetchCustomers = async (groupDate = activeDateGroup.value, options = {}) => {
    try {
      isLoading.value = true;

      const skipGroups = Boolean(options.skipGroups);

      if (!skipGroups) {
        try {
          await fetchDailyGroups();
        } catch (groupError) {
          console.warn("fetchDailyGroups failed, continue fetchCustomers:", groupError);
        }
      }

      const actualDate = groupDate || activeDateGroup.value || "";
      const dateParam = actualDate ? `&group_date=${encodeURIComponent(actualDate)}` : "";
      const json = await requestJson(`${CUSTOMER_LIST_API}?page=1&page_size=200${dateParam}`);

      if (json && json.success && json.data) {
        const rawItems = Array.isArray(json.data.items)
          ? json.data.items
          : Array.isArray(json.data.list)
            ? json.data.list
            : [];

        let normalizedItems = rawItems
          .map(normalizeCustomer)
          .sort((a, b) => (b.id || 0) - (a.id || 0));

        // 当前分组为空，直接兜底查全量客户
        if (!normalizedItems.length) {
          const fallbackJson = await requestJson(`${CUSTOMER_LIST_API}?page=1&page_size=200`);
          const fallbackRawItems = Array.isArray(fallbackJson?.data?.items)
            ? fallbackJson.data.items
            : Array.isArray(fallbackJson?.data?.list)
              ? fallbackJson.data.list
              : [];

          normalizedItems = fallbackRawItems
            .map(normalizeCustomer)
            .sort((a, b) => (b.id || 0) - (a.id || 0));
        }

        customers.value = normalizedItems;
        searchKeyword.value = "";

        const validIds = new Set(customers.value.map((item) => item.id));
        selectedCustomerIds.value = selectedCustomerIds.value.filter((id) =>
          validIds.has(id)
        );
      } else {
        customers.value = [];
        selectedCustomerIds.value = [];
      }
    } catch (error) {
      console.error("fetchCustomers error:", error);
      customers.value = [];
      selectedCustomerIds.value = [];
    } finally {
      isLoading.value = false;
    }
  };

  const fetchTaskOverview = async () => {
    try {
      taskOverviewLoading.value = true;

      const summaryJson = await requestJson(DISCOVERY_TASK_SUMMARY_API);
      const summaryData = summaryJson?.data || {};

      taskOverview.value = {
        total: Number(summaryData.total || 0),
        queued: Number(summaryData.queued || 0),
        running: Number(summaryData.running || 0),
        success: Number(summaryData.success || 0),
        failed: Number(summaryData.failed || 0)
      };

      const runningJson = await requestJson(
        `${DISCOVERY_TASK_LIST_API}?page=1&page_size=10&status=running`
      );
      runningDiscoveryTasks.value = Array.isArray(runningJson?.data?.list)
        ? runningJson.data.list
        : [];

      const recentJson = await requestJson(
        `${DISCOVERY_TASK_LIST_API}?page=1&page_size=3`
      );
      recentDiscoveryTasks.value = Array.isArray(recentJson?.data?.list)
        ? recentJson.data.list.slice(0, 3)
        : [];
    } catch (error) {
      console.error("fetchTaskOverview error:", error);
    } finally {
      taskOverviewLoading.value = false;
    }
  };

  const refreshDashboardContext = async () => {
    try {
      await fetchOwnerOptions();
    } catch (error) {
      console.warn("fetchOwnerOptions failed:", error);
    }

    try {
      await fetchDailyGroups();
    } catch (error) {
      console.warn("fetchDailyGroups failed:", error);
    }

    try {
      await fetchCustomers(activeDateGroup.value, { skipGroups: true });
    } catch (error) {
      console.warn("fetchCustomers failed:", error);
    }

    try {
      await fetchTaskOverview();
    } catch (error) {
      console.warn("fetchTaskOverview failed:", error);
    }
  };

  const stopTaskOverviewPolling = () => {
    if (!taskOverviewTimer) return;
    clearInterval(taskOverviewTimer);
    taskOverviewTimer = null;
  };

  const startTaskOverviewPolling = () => {
    if (taskOverviewTimer) return;

    // 仅在客户发现 / 客户资产页轮询；其它页停掉，避免整站卡顿
    taskOverviewTimer = setInterval(async () => {
      try {
        const tab = String(ctx.activeTab || "");
        if (tab !== "dashboard" && tab !== "agent") return;

        await fetchTaskOverview();

        const latestFinished = (recentDiscoveryTasks.value || [])
          .filter((task) => ["success", "completed"].includes(String(task?.status || "").toLowerCase()))
          .sort((a, b) => new Date(b?.updated_at || b?.finished_at || 0) - new Date(a?.updated_at || a?.finished_at || 0))[0];

        const signature = latestFinished
          ? `${latestFinished.id}-${latestFinished.total_built || 0}-${latestFinished.updated_at || latestFinished.finished_at || ""}`
          : "";

        // 客户列表刷新只在客户资产页做，避免发现页被列表请求拖慢
        if (tab !== "dashboard") return;

        if (signature && signature !== lastSuccessSignature) {
          lastSuccessSignature = signature;

          await fetchDailyGroups();

          if (dailyGroupsData.value.length > 0) {
            activeDateGroup.value = dailyGroupsData.value[0].date;
          } else {
            activeDateGroup.value = "";
          }

          await fetchCustomers(activeDateGroup.value, { skipGroups: true });
        }
      } catch (error) {
        console.error("taskOverview polling error:", error);
      }
    }, 4000);
  };

  const syncTaskOverviewPolling = () => {
    const tab = String(ctx.activeTab || "");
    if (tab === "dashboard" || tab === "agent") {
      startTaskOverviewPolling();
    } else {
      stopTaskOverviewPolling();
    }
  };

  const selectDateGroup = async (date) => {
    activeDateGroup.value = date;
    searchKeyword.value = "";
    selectedCustomerIds.value = [];
    await fetchCustomers(date, { skipGroups: true });
  };

  const toggleCustomerSelection = (id) => {
    if (selectedCustomerIds.value.includes(id)) {
      selectedCustomerIds.value = selectedCustomerIds.value.filter(
        (item) => item !== id
      );
    } else {
      selectedCustomerIds.value.push(id);
    }
  };

  const toggleSelectAll = () => {
    if (isAllSelected.value) {
      const visibleIds = new Set(filteredCustomers.value.map((item) => item.id));
      selectedCustomerIds.value = selectedCustomerIds.value.filter(
        (id) => !visibleIds.has(id)
      );
    } else {
      const merged = new Set([
        ...selectedCustomerIds.value,
        ...filteredCustomers.value.map((item) => item.id)
      ]);
      selectedCustomerIds.value = Array.from(merged);
    }
  };

  const copyText = async (text) => {
    if (!text) return;

    try {
      await navigator.clipboard.writeText(text);
      showToast(`已复制：${text}`);
    } catch (error) {
      showErrorToast("复制失败，请手动复制");
    }
  };

  const exportRowsToCsv = (rows, filename) => {
    if (!rows.length) {
      showErrorToast("当前没有可导出的客户");
      return;
    }

    const headers = Object.keys(rows[0]);
    const csvContent = [
      headers.join(","),
      ...rows.map((row) =>
        headers
          .map((header) => {
            const value = String(row[header] ?? "").replace(/"/g, '""');
            return `"${value}"`;
          })
          .join(",")
      )
    ].join("\n");

    const blob = new Blob(["\uFEFF" + csvContent], {
      type: "text/csv;charset=utf-8;"
    });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);
  };

  const buildExportRows = (rows) => {
    return rows.map((item) => ({
      公司名称: item.company_name || "",
      行业: item.industry || "",
      主营产品: item.main_products || "",
      联系人: item.contact_name || "",
      职位: item.contact_role || "",
      手机号: item.phone || "",
      邮箱: item.email || "",
      WhatsApp: item.whatsapp || "",
      官网: item.website || "",
      下任务人: item.discovery_task_user_name || "",
      来源任务ID: item.discovery_task_id || "",
      来源任务关键词: item.discovery_task_keyword || "",
      LinkedIn: item.linkedin_url || "",
      评分: item.score || 0,
      客户状态: item.status || "",
      AI摘要: item.ai_summary || "",
      发现时间: item.discovered_at || item.created_at || "",
      标签: Array.isArray(item.tags) ? item.tags.join(" / ") : ""
    }));
  };

  const exportSelected = (type = "csv") => {
    const rows = buildExportRows(selectedCustomers.value);

    if (!rows.length) {
      showErrorToast("请先勾选要导出的客户");
      return;
    }

    if (type === "csv") {
      exportRowsToCsv(rows, `selected-customers-${Date.now()}.csv`);
      showToast(`已导出 ${rows.length} 条客户`);
      return;
    }

    showToast(`当前仅实现 CSV 导出，已选中 ${rows.length} 条客户`);
  };

  const exportCurrentGroup = () => {
    const rows = buildExportRows(filteredCustomers.value);
    const groupName = activeDateGroup.value || "all";
    exportRowsToCsv(rows, `customers-group-${groupName}.csv`);
    showToast(`已导出当前公司夹，共 ${rows.length} 条客户`);
  };

  const buildPlannerPayload = (customerId) => {
    return {
      customer_id: customerId,
      stage: "first_touch",
      task_type: "email",
      priority: 3,
      force_regenerate: true,
      preferred_identity_key: "foreign_trade_ai_consultant"
    };
  };

  const runPlannerForCustomer = async (customerId) => {
    return requestJson(PLANNER_RUN_API, {
      method: "POST",
      headers: {
        "Content-Type": "application/json"
      },
      body: JSON.stringify(buildPlannerPayload(customerId))
    });
  };

  const generateDraftForCustomer = async (customer) => {
    if (!customer?.id) {
      showErrorToast("客户 ID 无效，无法生成开发信");
      return;
    }

    try {
      const json = await runPlannerForCustomer(customer.id);

      if (json?.success) {
        showToast(`已为 ${customer.company_name || "该客户"} 生成开发信草稿`);
      } else {
        throw new Error(json?.message || "生成失败");
      }
    } catch (error) {
      showErrorToast(`生成失败：${error?.message || "请检查 planner-run 接口"}`);
    }
  };

  const batchGenerateDrafts = async () => {
    if (!selectedCustomerIds.value.length) {
      showErrorToast("请先勾选客户，再批量生成开发信");
      return;
    }

    if (isGeneratingDrafts.value) return;

    const selectedMap = new Map(
      customers.value.map((item) => [item.id, item])
    );

    const queue = selectedCustomerIds.value
      .map((id) => selectedMap.get(id))
      .filter(Boolean);

    if (!queue.length) {
      showErrorToast("未找到有效客户，无法批量生成");
      return;
    }

    isGeneratingDrafts.value = true;
    draftBatchProgress.value = {
      running: true,
      total: queue.length,
      done: 0,
      success: 0,
      failed: 0,
      currentCustomerName: "",
      results: []
    };

    const concurrency = 3;
    let cursor = 0;

    const worker = async () => {
      while (cursor < queue.length) {
        const currentIndex = cursor;
        cursor += 1;

        const customer = queue[currentIndex];
        if (!customer?.id) {
          draftBatchProgress.value.done += 1;
          draftBatchProgress.value.failed += 1;
          draftBatchProgress.value.results.push({
            customerId: null,
            companyName: "未知客户",
            success: false,
            message: "客户ID无效"
          });
          continue;
        }

        draftBatchProgress.value.currentCustomerName =
          customer.company_name || `客户#${customer.id}`;

        try {
          const json = await runPlannerForCustomer(customer.id);

          if (!json?.success) {
            throw new Error(json?.message || "生成失败");
          }

          draftBatchProgress.value.success += 1;
          draftBatchProgress.value.results.push({
            customerId: customer.id,
            companyName: customer.company_name || `客户#${customer.id}`,
            success: true,
            message: "草稿生成成功"
          });
        } catch (error) {
          console.error("batchGenerateDrafts item error:", customer.id, error);

          draftBatchProgress.value.failed += 1;
          draftBatchProgress.value.results.push({
            customerId: customer.id,
            companyName: customer.company_name || `客户#${customer.id}`,
            success: false,
            message: error?.message || "未知错误"
          });
        } finally {
          draftBatchProgress.value.done += 1;
        }
      }
    };

    try {
      const workers = Array.from(
        { length: Math.min(concurrency, queue.length) },
        () => worker()
      );

      await Promise.all(workers);

      const { success, failed, results } = draftBatchProgress.value;
      const failedItems = results.filter((x) => !x.success);

      if (failedItems.length) {
        console.table(failedItems);
      }

      if (success > 0 && failed === 0) {
        showToast(`批量生成完成：成功 ${success} 条`);
      } else if (success > 0 && failed > 0) {
        showToast(`批量生成完成：成功 ${success} 条，失败 ${failed} 条`);
      } else {
        showErrorToast(`批量生成失败：共 ${failed} 条`);
      }
    } finally {
      draftBatchProgress.value.running = false;
      draftBatchProgress.value.currentCustomerName = "";
      isGeneratingDrafts.value = false;
    }
  };

  const deleteCustomer = async (customer) => {
    const ok = window.confirm(`确认删除客户「${customer.company_name || "未命名客户"}」吗？`);
    if (!ok) return;

    deletingCustomerId.value = customer.id;

    try {
      try {
        await requestJson(`${CUSTOMER_DELETE_API}/${customer.id}`, {
          method: "DELETE"
        });

        customers.value = customers.value.filter((item) => item.id !== customer.id);
        selectedCustomerIds.value = selectedCustomerIds.value.filter(
          (id) => id !== customer.id
        );

        showToast("客户已删除");
        await fetchDailyGroups();
      } catch (error) {
        customers.value = customers.value.filter((item) => item.id !== customer.id);
        selectedCustomerIds.value = selectedCustomerIds.value.filter(
          (id) => id !== customer.id
        );

        showToast("后端删除接口未接通，已先从前端列表移除");
      }
    } finally {
      deletingCustomerId.value = null;
    }
  };

  const viewTaskDetail = (task) => {
    const lines = [
      `任务ID：${task.id}`,
      `状态：${task.status}`,
      `步骤：${task.current_step || "unknown"}`,
      `进度：${task.progress_percent || 0}%`,
      `关键词：${task.keyword || "未命名任务"}`,
      `最新说明：${task.latest_message || "无"}`
    ];
    alert(lines.join("\n"));
  };

  const deleteTask = async (task) => {
    if (!task?.id) return;
    if (task.status === "running") {
      showErrorToast("运行中的任务不能删除");
      return;
    }

    const ok = window.confirm(`确认删除任务 #${task.id} 吗？`);
    if (!ok) return;

    taskDeleteLoadingId.value = task.id;

    try {
      await requestJson(`/api/agent/tasks/${task.id}/delete`, {
        method: "POST"
      });

      showToast(`任务 #${task.id} 已删除`);
      await fetchTaskOverview();
    } catch (error) {
      showErrorToast(`删除失败：${error?.message || "未知错误"}`);
    } finally {
      taskDeleteLoadingId.value = null;
    }
  };

  const retryTask = async (task) => {
    if (!task?.id) return;
    if (task.status === "running") {
      showErrorToast("运行中的任务不能重试");
      return;
    }

    taskRetryLoadingId.value = task.id;

    try {
      await requestJson(`/api/agent/tasks/${task.id}/retry`, {
        method: "POST"
      });

      showToast(`任务 #${task.id} 已重新加入执行队列`);
      await fetchTaskOverview();
    } catch (error) {
      showErrorToast(`重试失败：${error?.message || "未知错误"}`);
    } finally {
      taskRetryLoadingId.value = null;
    }
  };

  const hasQuickTag = (customer, tag) => {
    const tags = Array.isArray(customer?.tags) ? customer.tags : [];
    return tags.includes(tag);
  };

  const toggleQuickTag = async (customer, tag) => {
    if (!customer || !customer.id) return;

    const loadingKey = `${customer.id}:${tag}`;
    if (quickTagLoadingKey.value === loadingKey) return;

    quickTagLoadingKey.value = loadingKey;

    try {
      if (tag === "已电话") {
        const remark = window.prompt("请输入电话记录备注", "已电话沟通");
        if (remark === null) {
          quickTagLoadingKey.value = "";
          return;
        }

        await requestJson(`/api/customers/${customer.id}/actions/phone-call`, {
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

        customer.has_called = true;
        customer.call_count = Number(customer.call_count || 0) + 1;
        customer.last_called_at = new Date().toISOString().slice(0, 19).replace("T", " ");
        customer.last_phone_result = "connected";

        alert("电话记录已保存，已计入当前登录人");
      }

      if (tag === "已加微信") {
        const remark = window.prompt("请输入微信记录备注", "已添加微信");
        if (remark === null) {
          quickTagLoadingKey.value = "";
          return;
        }

        await requestJson(`/api/customers/${customer.id}/actions/wechat-add`, {
          method: "POST",
          headers: {
            "Content-Type": "application/json"
          },
          body: JSON.stringify({
            result: "added",
            remark: remark || "已添加微信"
          })
        });

        customer.has_wechat_added = true;
        customer.wechat_count = Number(customer.wechat_count || 0) + 1;
        customer.last_wechat_at = new Date().toISOString().slice(0, 19).replace("T", " ");
        customer.last_wechat_result = "added";

        alert("微信记录已保存，已计入当前登录人");
      }

      if (typeof fetchCustomers === "function") {
        await fetchCustomers();
      }
    } catch (error) {
      console.error("toggleQuickTag team action failed:", error);
      alert(`操作失败：${error?.message || "接口暂不可用"}`);
    } finally {
      quickTagLoadingKey.value = "";
    }
  };


  const syncCustomerOwner = async (customer, ownerName) => {
    if (!customer?.id) return null;
    const payload = await assignOwnerToCustomer(customer.id, ownerName);
    customer.owner_name = payload?.owner_name || "";
    customer.owner_updated_at = payload?.updated_at || "";
    return payload;
  };

  const viewCustomerDetail = (customer) => {
    if (window.TradeOSApp?.customerDrawerApi?.viewCustomerDetail) {
      window.TradeOSApp.customerDrawerApi.viewCustomerDetail(customer);
      return;
    }
    showToast("客户抽屉正在初始化，请稍后重试");
  };

  const startEditCustomer = (customer) => {
    if (window.TradeOSApp?.customerDrawerApi?.startEditCustomer) {
      window.TradeOSApp.customerDrawerApi.startEditCustomer(customer);
      return;
    }
    showToast("客户抽屉正在初始化，请稍后重试");
  };

  const assignOwnerToSelectedCustomers = async (ownerName) => {
    const list = selectedCustomers.value;
    if (!list.length) return;
    const normalized = String(ownerName || "").trim();
    await requestJson("/api/customers/assign-owner", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        customer_ids: list.map((item) => item.id),
        owner_name: normalized || null,
        assigned_by: getCurrentUserName(),
        sync_tasks: true
      })
    });
    list.forEach((customer) => {
      customer.owner_name = normalized;
      customer.owner_updated_at = new Date().toISOString();
    });
    await fetchOwnerOptions();
    showToast(`已为 ${list.length} 个客户设置负责人：${normalized || '待分配'}`);
  };

  // 首屏不要立刻拉客户资产；由主入口按当前 tab 懒加载
  // refreshDashboardContext().catch(() => {});

  return {
    requestJson,
    startTaskOverviewPolling,
    stopTaskOverviewPolling,
    syncTaskOverviewPolling,

    customers,
    totalCustomers,
    todayCount,
    dailyGroupsData,
    isLoading,
    searchKeyword,
    selectedCustomerIds,
    activeDateGroup,
    isGeneratingDrafts,
    deletingCustomerId,

    draftBatchProgress,
    ownerScope,
    filterHasEmail,
    filterDraftLevel,
    filterOpenLevel,
    filterHasCalled,
    filterHasWechat,

    taskOverview,
    runningDiscoveryTasks,
    recentDiscoveryTasks,
    taskOverviewLoading,
    taskDeleteLoadingId,
    taskRetryLoadingId,
    quickTagLoadingKey,

    dailyGroups,
    currentGroupCustomers,
    filteredCustomers,
    isAllSelected,
    selectedCount,
    selectedCustomers,
    ownerOptions,
    ownerDirectory,
    fetchOwnerOptions,
    getCurrentUserName,
    assignOwnerToSelectedCustomers,
    syncCustomerOwner,

    formatFolderDate,
    fetchDailyGroups,
    fetchCustomers,
    fetchTaskOverview,
    refreshDashboardContext,
    selectDateGroup,
    toggleCustomerSelection,
    toggleSelectAll,
    copyText,
    exportSelected,
    exportCurrentGroup,
    generateDraftForCustomer,
    batchGenerateDrafts,
    deleteCustomer,
    viewCustomerDetail,
    startEditCustomer,

    viewTaskDetail,
    deleteTask,
    retryTask,

    hasQuickTag,
    toggleQuickTag
  };
};