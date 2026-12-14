/**
 * 团队看板（原生 JS）
 */
(function () {
  "use strict";

  var SCORE_RULES = {
    discovery_task_count: 2,
    phone_call_count: 3,
    customer_assigned_count: 4
  };

  var state = {
    loading: false,
    errorMessage: "",
    users: [],
    detailVisible: false,
    detailLoading: false,
    detailUser: null,
    detailActionType: "",
    detailItems: [],
    detailTotal: 0,
    createLoading: false
  };

  var D = window.HxDom;

  async function requestJson(url, options) {
    var response = await fetch(url, options || {});
    var text = await response.text();
    var data = null;
    try {
      data = text ? JSON.parse(text) : null;
    } catch (e) {
      throw new Error(text || "接口返回不是合法 JSON");
    }
    if (!response.ok || (data && data.success === false)) {
      throw new Error((data && (data.detail || data.message)) || ("请求失败：" + response.status));
    }
    return data;
  }

  function calcContributionScore(user) {
    return Object.keys(SCORE_RULES).reduce(function (sum, key) {
      return sum + Number(user[key] || 0) * SCORE_RULES[key];
    }, 0);
  }

  function enhanceUser(user) {
    var u = Object.assign({}, user);
    u.contribution_score = calcContributionScore(user);
    u.core_action_count =
      Number(user.discovery_task_count || 0) +
      Number(user.phone_call_count || 0) +
      Number(user.customer_assigned_count || 0);
    return u;
  }

  function rankedUsers() {
    return state.users
      .map(enhanceUser)
      .sort(function (a, b) {
        if (Number(b.contribution_score) !== Number(a.contribution_score)) {
          return Number(b.contribution_score) - Number(a.contribution_score);
        }
        if (Number(b.wechat_added_count || 0) !== Number(a.wechat_added_count || 0)) {
          return Number(b.wechat_added_count || 0) - Number(a.wechat_added_count || 0);
        }
        if (Number(b.phone_call_count || 0) !== Number(a.phone_call_count || 0)) {
          return Number(b.phone_call_count || 0) - Number(a.phone_call_count || 0);
        }
        return Number(b.discovery_task_count || 0) - Number(a.discovery_task_count || 0);
      })
      .map(function (user, index) {
        return Object.assign({}, user, { rank: index + 1 });
      });
  }

  function totalsOf(users) {
    return users.reduce(
      function (acc, item) {
        acc.contribution_score += Number(item.contribution_score || 0);
        acc.discovery_task_count += Number(item.discovery_task_count || 0);
        acc.phone_call_count += Number(item.phone_call_count || 0);
        acc.wechat_added_count += Number(item.wechat_added_count || 0);
        return acc;
      },
      { contribution_score: 0, discovery_task_count: 0, phone_call_count: 0, wechat_added_count: 0 }
    );
  }

  function contributionLevel(user) {
    var score = Number(user.contribution_score || 0);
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

  function buildQuery() {
    var params = new URLSearchParams();
    var from = document.getElementById("dateFrom").value;
    var to = document.getElementById("dateTo").value;
    if (from) params.set("date_from", from);
    if (to) params.set("date_to", to);
    var q = params.toString();
    return q ? "?" + q : "";
  }

  function render() {
    var ranked = rankedUsers();
    var totals = totalsOf(ranked);
    var top = ranked.length ? ranked[0] : null;
    var avg = ranked.length ? Math.round(totals.contribution_score / ranked.length) : 0;

    D.setText(document.getElementById("kpiScore"), D.formatNumber(totals.contribution_score));
    D.setText(document.getElementById("kpiTop"), top ? top.user_name || top.username : "暂无");
    D.setText(document.getElementById("kpiAvg"), D.formatNumber(avg));
    D.setText(document.getElementById("kpiPhone"), D.formatNumber(totals.phone_call_count));
    D.setText(document.getElementById("kpiWa"), D.formatNumber(totals.wechat_added_count));
    D.setText(document.getElementById("kpiDisc"), D.formatNumber(totals.discovery_task_count));

    D.show(document.getElementById("teamLoading"), state.loading);
    var empty = document.getElementById("teamEmpty");
    var wrap = document.getElementById("teamTableWrap");
    if (state.errorMessage) {
      D.show(empty, true);
      D.show(wrap, false);
      D.setText(empty, state.errorMessage);
      return;
    }
    if (!ranked.length && !state.loading) {
      D.show(empty, true);
      D.show(wrap, false);
      D.setText(empty, "暂无团队成员数据");
      return;
    }
    D.show(empty, false);
    D.show(wrap, true);
    document.getElementById("teamTableBody").innerHTML = ranked
      .map(function (user) {
        var name = user.user_name || user.username || "未知用户";
        var delBtn =
          String(user.role || "").toLowerCase() === "admin"
            ? ""
            : '<button type="button" class="team-btn team-btn--danger team-btn--small" data-act="delete" data-uid="' +
              D.escapeHtml(user.user_id) +
              '">删除</button>';
        return (
          "<tr>" +
          "<td><span class=\"" +
          rankClass(user.rank) +
          '">#' +
          user.rank +
          "</span></td>" +
          '<td><div class="team-user"><div class="team-avatar">' +
          D.escapeHtml(String(name).slice(0, 1)) +
          '</div><div><div class="team-user-name">' +
          D.escapeHtml(name) +
          '</div><div class="team-user-meta">@' +
          D.escapeHtml(user.username || "-") +
          " · ID " +
          D.escapeHtml(user.user_id) +
          "</div></div></div></td>" +
          '<td><strong class="team-score">' +
          D.formatNumber(user.contribution_score) +
          "</strong></td>" +
          '<td><span class="team-level">' +
          D.escapeHtml(contributionLevel(user)) +
          "</span></td>" +
          "<td><span class=\"team-badge" +
          (user.role === "admin" ? " team-badge--admin" : "") +
          '">' +
          D.escapeHtml(roleLabel(user.role)) +
          "</span></td>" +
          '<td class="team-number"><button type="button" class="team-link-number" data-act="phone" data-uid="' +
          D.escapeHtml(user.user_id) +
          '">' +
          D.formatNumber(user.phone_call_count) +
          "</button></td>" +
          '<td class="team-number"><button type="button" class="team-link-number" data-act="wa" data-uid="' +
          D.escapeHtml(user.user_id) +
          '">' +
          D.formatNumber(user.wechat_added_count) +
          "</button></td>" +
          '<td class="team-number">' +
          D.formatNumber(user.discovery_task_count) +
          "</td>" +
          '<td class="team-number">' +
          D.formatNumber(user.email_draft_count) +
          "</td>" +
          '<td class="team-number">' +
          D.formatNumber(user.email_sent_count) +
          "</td>" +
          '<td class="team-number">' +
          D.formatNumber(user.customer_assigned_count) +
          "</td>" +
          '<td class="team-number">' +
          D.formatNumber(user.current_customer_count) +
          "</td>" +
          '<td class="team-number">' +
          D.formatNumber(user.transferred_in_count) +
          "</td>" +
          '<td class="team-number">' +
          D.formatNumber(user.transferred_out_count) +
          "</td>" +
          '<td class="team-number">' +
          D.formatNumber(user.customer_released_count) +
          "</td>" +
          '<td><div class="team-row-actions"><button type="button" class="team-btn team-btn--ghost team-btn--small" data-act="reset" data-uid="' +
          D.escapeHtml(user.user_id) +
          '">重置密码</button>' +
          delBtn +
          "</div></td>" +
          "</tr>"
        );
      })
      .join("");
  }

  function findUser(uid) {
    return rankedUsers().find(function (u) {
      return String(u.user_id) === String(uid);
    });
  }

  async function fetchPerformance() {
    state.loading = true;
    state.errorMessage = "";
    render();
    try {
      var json = await requestJson("/api/team/performance" + buildQuery());
      var users = Array.isArray(json && json.data && json.data.users) ? json.data.users : [];
      state.users = users.map(enhanceUser);
    } catch (error) {
      state.errorMessage = error.message || "团队数据加载失败";
    } finally {
      state.loading = false;
      render();
    }
  }

  async function createUser() {
    var username = String(document.getElementById("createUsername").value || "").trim();
    var displayName = String(document.getElementById("createDisplayName").value || "").trim();
    if (!username || !displayName) {
      alert("请填写账号和姓名");
      return;
    }
    state.createLoading = true;
    document.getElementById("btnCreateUser").disabled = true;
    document.getElementById("btnCreateUser").textContent = "创建中...";
    try {
      await requestJson("/api/team/users", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          username: username,
          display_name: displayName,
          password: document.getElementById("createPassword").value || "123456",
          role: document.getElementById("createRole").value || "sales",
          status: document.getElementById("createStatus").value || "active"
        })
      });
      alert("用户创建成功");
      document.getElementById("createUsername").value = "";
      document.getElementById("createDisplayName").value = "";
      document.getElementById("createPassword").value = "123456";
      document.getElementById("createRole").value = "sales";
      document.getElementById("createStatus").value = "active";
      await fetchPerformance();
    } catch (error) {
      alert("创建失败：" + (error.message || "接口暂不可用"));
    } finally {
      state.createLoading = false;
      document.getElementById("btnCreateUser").disabled = false;
      document.getElementById("btnCreateUser").textContent = "创建用户";
    }
  }

  async function resetUserPassword(user) {
    if (!user || !user.user_id) return alert("用户信息异常");
    var password = window.prompt("请输入 " + (user.user_name || user.username) + " 的新密码", "12345678");
    if (password === null) return;
    if (!password || password.length < 6) return alert("新密码至少 6 位");
    try {
      var json = await requestJson("/api/team/users/" + user.user_id + "/reset-password", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ password: password })
      });
      alert(
        "密码已重置\n\n账号：" +
          (user.username || "-") +
          "\n姓名：" +
          (user.user_name || "-") +
          "\n新密码：" +
          ((json.data && json.data.new_password) || password)
      );
    } catch (error) {
      alert("重置失败：" + (error.message || "接口暂不可用"));
    }
  }

  async function deleteTeamUser(user) {
    if (!user || !user.user_id) return alert("用户信息异常");
    if (String(user.role || "").toLowerCase() === "admin") return alert("管理员账号不允许删除");
    var username = user.user_name || user.username || "ID " + user.user_id;
    if (
      !window.confirm(
        "确认删除业务员「" +
          username +
          "」吗？\n\n删除后：\n1. 该账号不能再登录\n2. 团队看板不再显示该员工\n3. 历史记录会保留\n4. 名下客户默认释放回公海"
      )
    ) {
      return;
    }
    if (window.prompt('请输入“确认删除”以继续删除 ' + username, "") !== "确认删除") {
      return alert("已取消删除");
    }
    try {
      var json = await requestJson("/api/team/users/" + user.user_id + "/delete", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ mode: "release", remark: "管理员从团队看板删除业务员" })
      });
      alert(
        "业务员已删除\n\n员工：" +
          username +
          "\n释放客户：" +
          ((json.data && json.data.affected_customers) || 0) +
          "\n释放任务：" +
          ((json.data && json.data.affected_tasks) || 0)
      );
      await fetchPerformance();
    } catch (error) {
      alert("删除失败：" + (error.message || "接口暂不可用"));
    }
  }

  async function openActionDetails(user, actionType) {
    var mask = document.getElementById("teamDetailMask");
    var body = document.getElementById("detailBody");
    mask.hidden = false;
    D.setText(
      document.getElementById("detailTitle"),
      (user.user_name || user.username || "员工") +
        " · " +
        (actionType === "phone_call" ? "电话明细" : "微信明细")
    );
    D.setHtml(body, '<div class="team-empty">正在加载明细...</div>');
    try {
      var params = new URLSearchParams();
      params.set("user_id", user.user_id);
      params.set("action_type", actionType);
      params.set("page", "1");
      params.set("page_size", "100");
      var from = document.getElementById("dateFrom").value;
      var to = document.getElementById("dateTo").value;
      if (from) params.set("date_from", from);
      if (to) params.set("date_to", to);
      var json = await requestJson("/api/team/action-details?" + params.toString());
      var items = Array.isArray(json.data && json.data.items) ? json.data.items : [];
      var total = Number((json.data && json.data.total) || 0);
      D.setText(document.getElementById("detailSub"), "共 " + D.formatNumber(total) + " 条记录");
      if (!items.length) {
        D.setHtml(body, '<div class="team-empty">暂无明细记录</div>');
        return;
      }
      body.innerHTML =
        '<div class="team-detail-list">' +
        items
          .map(function (item) {
            return (
              '<div class="team-detail-item"><div class="team-detail-item__main"><div class="team-detail-company">' +
              D.escapeHtml(item.company_name || "未知客户") +
              '</div><div class="team-detail-meta">客户ID ' +
              D.escapeHtml(item.customer_id || "-") +
              (item.contact_name ? " · " + D.escapeHtml(item.contact_name) : "") +
              (item.industry ? " · " + D.escapeHtml(item.industry) : "") +
              '</div></div><div class="team-detail-contact"><div>电话：' +
              D.escapeHtml(item.phone || "暂无") +
              "</div><div>邮箱：" +
              D.escapeHtml(item.email || "暂无") +
              "</div>" +
              (item.website ? "<div>官网：" + D.escapeHtml(item.website) + "</div>" : "") +
              '</div><div class="team-detail-note"><div>结果：' +
              D.escapeHtml(item.action_result || "-") +
              "</div><div>备注：" +
              D.escapeHtml(item.remark || "-") +
              "</div><div>时间：" +
              D.escapeHtml(item.created_at || "-") +
              "</div></div></div>"
            );
          })
          .join("") +
        "</div>";
    } catch (error) {
      alert("明细加载失败：" + (error.message || "接口暂不可用"));
      mask.hidden = true;
    }
  }

  function bind() {
    document.getElementById("btnGoWorkspace").onclick = function () {
      location.href = "index.html?stage=workspace&tab=dashboard";
    };
    document.getElementById("btnGoDashboard").onclick = function () {
      location.href = "dashboard.html";
    };
    document.getElementById("btnRefresh").onclick = fetchPerformance;
    document.getElementById("btnFilter").onclick = fetchPerformance;
    document.getElementById("btnFilterAll").onclick = function () {
      document.getElementById("dateFrom").value = "";
      document.getElementById("dateTo").value = "";
      fetchPerformance();
    };
    document.getElementById("btnCreateUser").onclick = createUser;
    document.getElementById("btnCloseDetail").onclick = function () {
      document.getElementById("teamDetailMask").hidden = true;
    };
    document.getElementById("teamDetailMask").addEventListener("click", function (e) {
      if (e.target.id === "teamDetailMask") e.currentTarget.hidden = true;
    });
    document.getElementById("teamTableBody").addEventListener("click", function (e) {
      var btn = e.target.closest("[data-act]");
      if (!btn) return;
      var user = findUser(btn.getAttribute("data-uid"));
      if (!user) return;
      var act = btn.getAttribute("data-act");
      if (act === "phone") openActionDetails(user, "phone_call");
      else if (act === "wa") openActionDetails(user, "wechat_added");
      else if (act === "reset") resetUserPassword(user);
      else if (act === "delete") deleteTeamUser(user);
    });
  }

  bind();
  fetchPerformance();
})();
