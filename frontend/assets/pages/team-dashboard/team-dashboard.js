const { createApp, reactive, computed, onMounted } = Vue;

createApp({
  setup() {
    const state = reactive({
      loading: false,
      errorMessage: "",
      dateFrom: "",
      dateTo: "",
      users: [],
      createForm: {
        username: "",
        display_name: "",
        password: "123456",
        role: "sales",
        status: "active"
      },
      createLoading: false,
      detailVisible: false,
      detailLoading: false,
      detailUser: null,
      detailActionType: "",
      detailItems: [],
      detailTotal: 0
    });

    const SCORE_RULES = {
      discovery_task_count: 2,
      phone_call_count: 3,
      customer_assigned_count: 4
    };

    async function requestJson(url, options = {}) {
      const response = await fetch(url, options);
      const text = await response.text();

      let data = null;
      try {
        data = text ? JSON.parse(text) : null;
      } catch (error) {
        throw new Error(text || "接口返回不是合法 JSON");
      }

      if (!response.ok || data?.success === false) {
        throw new Error(data?.detail || data?.message || `请求失败：${response.status}`);
      }

      return data;
    }

    function formatNumber(value) {
      return Number(value || 0).toLocaleString("zh-CN");
    }

    function buildQuery() {
      const params = new URLSearchParams();
      if (state.dateFrom) params.set("date_from", state.dateFrom);
      if (state.dateTo) params.set("date_to", state.dateTo);
      const q = params.toString();
      return q ? `?${q}` : "";
    }

    function calcContributionScore(user) {
      return Object.entries(SCORE_RULES).reduce((sum, [key, weight]) => {
        return sum + Number(user?.[key] || 0) * weight;
      }, 0);
    }

    function calcCoreActionCount(user) {
      return (
        Number(user?.discovery_task_count || 0) +
        Number(user?.phone_call_count || 0) +
        Number(user?.customer_assigned_count || 0)
      );
    }

    function enhanceUser(user) {
      const contribution_score = calcContributionScore(user);
      const core_action_count = calcCoreActionCount(user);

      return {
        ...user,
        contribution_score,
        core_action_count
      };
    }

    async function fetchPerformance() {
      state.loading = true;
      state.errorMessage = "";

      try {
        const json = await requestJson(`/api/team/performance${buildQuery()}`);
        const users = Array.isArray(json?.data?.users) ? json.data.users : [];
        state.users = users.map(enhanceUser);
      } catch (error) {
        console.error("fetchPerformance failed:", error);
        state.errorMessage = error?.message || "团队数据加载失败";
      } finally {
        state.loading = false;
      }
    }

    const totals = computed(() => {
      return state.users.reduce(
        (acc, item) => {
          acc.contribution_score += Number(item.contribution_score || 0);
          acc.core_action_count += Number(item.core_action_count || 0);
          acc.discovery_task_count += Number(item.discovery_task_count || 0);
          acc.email_draft_count += Number(item.email_draft_count || 0);
          acc.email_sent_count += Number(item.email_sent_count || 0);
          acc.phone_call_count += Number(item.phone_call_count || 0);
          acc.wechat_added_count += Number(item.wechat_added_count || 0);
          acc.current_customer_count += Number(item.current_customer_count || 0);
          return acc;
        },
        {
          contribution_score: 0,
          core_action_count: 0,
          discovery_task_count: 0,
          email_draft_count: 0,
          email_sent_count: 0,
          phone_call_count: 0,
          wechat_added_count: 0,
          current_customer_count: 0
        }
      );
    });

    const rankedUsers = computed(() => {
      return [...state.users]
        .map(enhanceUser)
        .sort((a, b) => {
          if (Number(b.contribution_score || 0) !== Number(a.contribution_score || 0)) {
            return Number(b.contribution_score || 0) - Number(a.contribution_score || 0);
          }

          if (Number(b.wechat_added_count || 0) !== Number(a.wechat_added_count || 0)) {
            return Number(b.wechat_added_count || 0) - Number(a.wechat_added_count || 0);
          }

          if (Number(b.phone_call_count || 0) !== Number(a.phone_call_count || 0)) {
            return Number(b.phone_call_count || 0) - Number(a.phone_call_count || 0);
          }

          return Number(b.discovery_task_count || 0) - Number(a.discovery_task_count || 0);
        })
        .map((user, index) => ({
          ...user,
          rank: index + 1
        }));
    });

    const topUser = computed(() => {
      return rankedUsers.value.length ? rankedUsers.value[0] : null;
    });

    const avgContributionScore = computed(() => {
      if (!state.users.length) return 0;
      return Math.round(Number(totals.value.contribution_score || 0) / state.users.length);
    });

    async function createUser() {
      const username = String(state.createForm.username || "").trim();
      const displayName = String(state.createForm.display_name || "").trim();

      if (!username || !displayName) {
        alert("请填写账号和姓名");
        return;
      }

      state.createLoading = true;

      try {
        await requestJson("/api/team/users", {
          method: "POST",
          headers: {
            "Content-Type": "application/json"
          },
          body: JSON.stringify({
            username,
            display_name: displayName,
            password: state.createForm.password || "123456",
            role: state.createForm.role || "sales",
            status: state.createForm.status || "active"
          })
        });

        alert("用户创建成功");

        state.createForm.username = "";
        state.createForm.display_name = "";
        state.createForm.password = "123456";
        state.createForm.role = "sales";
        state.createForm.status = "active";

        await fetchPerformance();
      } catch (error) {
        alert(`创建失败：${error?.message || "接口暂不可用"}`);
      } finally {
        state.createLoading = false;
      }
    }

    async function deleteTeamUser(user) {
      if (!user || !user.user_id) {
        alert("用户信息异常");
        return;
      }

      if (String(user.role || "").toLowerCase() === "admin") {
        alert("管理员账号不允许删除");
        return;
      }

      const username = user.user_name || user.username || `ID ${user.user_id}`;

      const firstConfirm = window.confirm(
        `确认删除业务员「${username}」吗？\n\n删除后：\n1. 该账号不能再登录\n2. 团队看板不再显示该员工\n3. 历史电话、微信、贡献记录会保留\n4. 该员工名下客户默认释放回公海`
      );

      if (!firstConfirm) return;

      const secondConfirm = window.prompt(
        `请输入“确认删除”以继续删除 ${username}`,
        ""
      );

      if (secondConfirm !== "确认删除") {
        alert("已取消删除");
        return;
      }

      try {
        const json = await requestJson(`/api/team/users/${user.user_id}/delete`, {
          method: "POST",
          headers: {
            "Content-Type": "application/json"
          },
          body: JSON.stringify({
            mode: "release",
            remark: "管理员从团队看板删除业务员"
          })
        });

        alert(
          `业务员已删除\n\n员工：${username}\n释放客户：${json?.data?.affected_customers || 0}\n释放任务：${json?.data?.affected_tasks || 0}`
        );

        await fetchPerformance();
      } catch (error) {
        alert(`删除失败：${error?.message || "接口暂不可用"}`);
      }
    }


    async function resetUserPassword(user) {
      if (!user || !user.user_id) {
        alert("用户信息异常");
        return;
      }

      const defaultPassword = "12345678";
      const password = window.prompt(
        `请输入 ${user.user_name || user.username} 的新密码`,
        defaultPassword
      );

      if (password === null) return;

      if (!password || password.length < 6) {
        alert("新密码至少 6 位");
        return;
      }

      try {
        const json = await requestJson(`/api/team/users/${user.user_id}/reset-password`, {
          method: "POST",
          headers: {
            "Content-Type": "application/json"
          },
          body: JSON.stringify({
            password
          })
        });

        alert(
          `密码已重置\n\n账号：${user.username || "-"}\n姓名：${user.user_name || "-"}\n新密码：${json?.data?.new_password || password}`
        );
      } catch (error) {
        alert(`重置失败：${error?.message || "接口暂不可用"}`);
      }
    }

    function actionTypeLabel(actionType) {
      if (actionType === "phone_call") return "电话明细";
      if (actionType === "wechat_added") return "微信明细";
      return "动作明细";
    }

    async function openActionDetails(user, actionType) {
      if (!user || !user.user_id) {
        alert("员工信息异常");
        return;
      }

      state.detailVisible = true;
      state.detailLoading = true;
      state.detailUser = user;
      state.detailActionType = actionType;
      state.detailItems = [];
      state.detailTotal = 0;

      try {
        const params = new URLSearchParams();
        params.set("user_id", user.user_id);
        params.set("action_type", actionType);
        params.set("page", "1");
        params.set("page_size", "100");

        if (state.dateFrom) params.set("date_from", state.dateFrom);
        if (state.dateTo) params.set("date_to", state.dateTo);

        const json = await requestJson(`/api/team/action-details?${params.toString()}`);
        state.detailItems = Array.isArray(json?.data?.items) ? json.data.items : [];
        state.detailTotal = Number(json?.data?.total || 0);
      } catch (error) {
        alert(`明细加载失败：${error?.message || "接口暂不可用"}`);
      } finally {
        state.detailLoading = false;
      }
    }

    function closeActionDetails() {
      state.detailVisible = false;
      state.detailLoading = false;
      state.detailUser = null;
      state.detailActionType = "";
      state.detailItems = [];
      state.detailTotal = 0;
    }


    function contributionLevel(user) {
      const score = Number(user?.contribution_score || 0);

      if (score >= 100) return "核心贡献";
      if (score >= 50) return "高贡献";
      if (score >= 20) return "稳定推进";
      if (score > 0) return "开始行动";
      return "暂无动作";
    }

    function roleLabel(role) {
      if (role === "admin") return "管理员";
      if (role === "manager") return "主管";
      return "销售";
    }

    function rankClass(rank) {
      if (rank === 1) return "team-rank team-rank--gold";
      if (rank === 2) return "team-rank team-rank--silver";
      if (rank === 3) return "team-rank team-rank--bronze";
      return "team-rank";
    }

    function goWorkspace() {
      window.location.href = "index.html?stage=workspace&tab=dashboard";
    }

    function goDashboard() {
      window.location.href = "dashboard.html";
    }

    onMounted(() => {
      fetchPerformance();
    });

    return {
      state,
      totals,
      rankedUsers,
      topUser,
      avgContributionScore,
      formatNumber,
      fetchPerformance,
      createUser,
      resetUserPassword,
      deleteTeamUser,
      openActionDetails,
      closeActionDetails,
      actionTypeLabel,
      contributionLevel,
      roleLabel,
      rankClass,
      goWorkspace,
      goDashboard
    };
  }
}).mount("#teamApp");
