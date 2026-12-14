/**
 * [FILE ROLE NOTE] 任务中心主脚本（原生 JS，无 Vue）
 * 功能: 负责任务列表、筛选、分页、负责人、打开分阶、任务详情抽屉联动。
 * 调用方: task-center.html
 * 依赖: HxDom / HxSession / auth-fetch；调用 /api/outreach/tasks*
 * 删除建议: 不能删；任务中心无法使用
 */
(function () {
  "use strict";

  var D = window.HxDom;
  var API_BASE = "/api";
  var PAGE_NAME = "./task-center.html";

  var SCENE_TABS = [
    { label: "首次触达", value: "first_touch" },
    { label: "意向客户触达", value: "intent_followup" },
    { label: "高意向客户触达", value: "high_intent_followup" },
    { label: "沙龙邀约", value: "salon_invite" }
  ];

  var STATUS_TABS = [
    { label: "全部", value: "all" },
    { label: "草稿", value: "draft" },
    { label: "待审核", value: "pending" },
    { label: "已发送", value: "sent" },
    { label: "失败", value: "failed" },
    { label: "已打开", value: "opened" },
    { label: "已回复", value: "replied" }
  ];

  var BATCH_SOURCES = [
    { label: "当前场景客户", value: "current_scene_customers" },
    { label: "已读客户", value: "opened_customers" },
    { label: "高意向客户", value: "high_intent_customers" },
    { label: "已回复客户", value: "replied_customers" }
  ];

  var state = {
    filters: {
      keyword: "",
      date: "",
      scene: "first_touch",
      status: "all",
      ownerScope: "all",
      openLevel: "",
      hasCalled: "",
      hasWechat: ""
    },
    mailAccounts: [],
    tasks: [],
    total: 0,
    page: 1,
    pageSize: 100,
    loading: false,
    mailLoading: false,
    saving: false,
    batchCreating: false,
    batchSending: false,
    batchAssigning: false,
    sendingTaskIds: [],
    errorMessage: "",
    selectedTaskIds: [],
    bulkMailAccountId: null,
    drawerVisible: false,
    activeTask: null,
    isEditMode: false,
    editForm: { subject: "", body: "" },
    ownerDraft: "",
    activeTaskEvents: [],
    timelineLoading: false,
    ownerOptions: [],
    batchCreateModalVisible: false,
    batchCreateForm: {
      scene_key: "first_touch",
      customer_source: "current_scene_customers",
      mail_account_id: null,
      limit: 10,
      remark: "",
      force_regenerate: false
    },
    keywordTimer: 0
  };

  var el = {};

  function $(id) {
    return document.getElementById(id);
  }

  function escapeHtml(value) {
    return D && D.escapeHtml ? D.escapeHtml(value) : String(value == null ? "" : value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function setText(node, text) {
    if (D && D.setText) D.setText(node, text);
    else if (node) node.textContent = text == null ? "" : String(text);
  }

  function show(node, visible) {
    if (D && D.show) D.show(node, visible);
    else if (node) node.hidden = !visible;
  }

  function nowText() {
    var now = new Date();
    var yyyy = now.getFullYear();
    var mm = String(now.getMonth() + 1).padStart(2, "0");
    var dd = String(now.getDate()).padStart(2, "0");
    var hh = String(now.getHours()).padStart(2, "0");
    var mi = String(now.getMinutes()).padStart(2, "0");
    var ss = String(now.getSeconds()).padStart(2, "0");
    return yyyy + "-" + mm + "-" + dd + " " + hh + ":" + mi + ":" + ss;
  }

  function getSceneLabel(sceneKey) {
    var map = {
      first_touch: "首次触达",
      intent_followup: "意向客户触达",
      high_intent_followup: "高意向客户触达",
      salon_invite: "沙龙邀约"
    };
    return map[sceneKey] || sceneKey || "--";
  }

  function getMailAccountLabel(mailAccountId) {
    var target = state.mailAccounts.find(function (item) {
      return item.id === mailAccountId;
    });
    if (!target) return "未选择";
    return target.account_name + "（" + target.email + "）";
  }

  function getCurrentUserName() {
    try {
      var user = window.HxSession && HxSession.getUser ? HxSession.getUser() : null;
      if (user) {
        return user.name || user.display_name || user.username || user.email || "我";
      }
      var raw = localStorage.getItem("tradeos_session_v1");
      var parsed = raw ? JSON.parse(raw) : null;
      var cu = parsed && parsed.currentUser;
      return (cu && (cu.name || cu.display_name || cu.username || cu.email)) || "我";
    } catch (error) {
      return "我";
    }
  }

  function ensureLoggedIn() {
    if (window.HxSession && HxSession.isLoggedIn && HxSession.isLoggedIn()) return true;
    location.replace("./login.html?next=" + encodeURIComponent(PAGE_NAME));
    return false;
  }

  function redirectLogin() {
    location.replace("./login.html?next=" + encodeURIComponent(PAGE_NAME));
  }

  async function requestJson(url, options) {
    options = options || {};
    var headers = Object.assign(
      { "Content-Type": "application/json" },
      options.headers || {}
    );
    var resp = await fetch(url, Object.assign({}, options, { headers: headers }));
    var text = await resp.text();
    var data = null;
    try {
      data = text ? JSON.parse(text) : null;
    } catch (e) {
      throw new Error("接口返回不是合法 JSON：" + url);
    }
    if (resp.status === 401) {
      redirectLogin();
      throw new Error((data && (data.detail || data.message)) || "请先登录");
    }
    if (!resp.ok) {
      throw new Error((data && (data.detail || data.message)) || ("请求失败：" + resp.status));
    }
    return data;
  }

  function mapTaskItem(item) {
    return {
      id: item.id,
      customer_id: item.customer_id != null ? item.customer_id : null,
      company_name: item.company_name || "",
      contact_name: item.contact_name || "",
      email: item.email || "",
      scene_key: item.scene_key || "",
      mail_account_id: item.mail_account_id != null ? item.mail_account_id : null,
      mail_account_name: item.mail_account_name || "",
      mail_account_email: item.mail_account_email || "",
      subject: item.subject || "",
      body: item.body || "",
      review_status: item.review_status || "pending",
      send_status: item.send_status || "draft",
      reply_status: item.reply_status || "none",
      open_count: Number(item.open_count || 0),
      open_level: Number(item.open_level || 0),
      first_opened_at: item.first_opened_at || "",
      last_opened_at: item.last_opened_at || "",
      call_count: Number(item.call_count || 0),
      wechat_count: Number(item.wechat_count || 0),
      last_called_at: item.last_called_at || "",
      last_wechat_at: item.last_wechat_at || "",
      updated_at: item.updated_at || "",
      owner_name: item.owner_name || "",
      owner_id: item.owner_id || "",
      error_message: item.error_message || ""
    };
  }

  function getFilteredTasks() {
    var keyword = String(state.filters.keyword || "").trim().toLowerCase();
    var currentUserName = getCurrentUserName();

    return state.tasks.filter(function (task) {
      var matchScene = state.filters.scene ? task.scene_key === state.filters.scene : true;
      var matchStatus = true;

      if (state.filters.status !== "all") {
        if (state.filters.status === "draft") matchStatus = task.send_status === "draft";
        else if (state.filters.status === "pending") matchStatus = task.review_status === "pending";
        else if (state.filters.status === "sent") matchStatus = task.send_status === "sent";
        else if (state.filters.status === "failed") matchStatus = task.send_status === "failed";
        else if (state.filters.status === "opened") matchStatus = Number(task.open_count || 0) > 0;
        else if (state.filters.status === "replied") matchStatus = task.reply_status === "replied";
      }

      var matchKeyword = keyword
        ? [
            task.company_name,
            task.contact_name,
            task.email,
            task.subject,
            task.body,
            task.error_message,
            task.owner_name
          ]
            .join(" ")
            .toLowerCase()
            .indexOf(keyword) !== -1
        : true;

      var matchDate = state.filters.date
        ? String(task.updated_at || "").slice(0, 10) === state.filters.date
        : true;

      var matchOwnerScope =
        state.filters.ownerScope === "all"
          ? true
          : state.filters.ownerScope === "mine"
            ? (task.owner_name || "") === currentUserName
            : !task.owner_name;

      var matchOpenLevel =
        state.filters.openLevel === ""
          ? true
          : Number(task.open_level || 0) >= Number(state.filters.openLevel);

      var matchHasCalled =
        state.filters.hasCalled === ""
          ? true
          : state.filters.hasCalled === "1"
            ? Number(task.call_count || 0) > 0
            : Number(task.call_count || 0) === 0;

      var matchHasWechat =
        state.filters.hasWechat === ""
          ? true
          : state.filters.hasWechat === "1"
            ? Number(task.wechat_count || 0) > 0
            : Number(task.wechat_count || 0) === 0;

      return (
        matchScene &&
        matchStatus &&
        matchKeyword &&
        matchDate &&
        matchOwnerScope &&
        matchOpenLevel &&
        matchHasCalled &&
        matchHasWechat
      );
    });
  }

  function computeStats() {
    return {
      total: state.tasks.length,
      draft: state.tasks.filter(function (t) { return t.send_status === "draft"; }).length,
      pending: state.tasks.filter(function (t) { return t.review_status === "pending"; }).length,
      sent: state.tasks.filter(function (t) { return t.send_status === "sent"; }).length,
      failed: state.tasks.filter(function (t) { return t.send_status === "failed"; }).length,
      replied: state.tasks.filter(function (t) { return t.reply_status === "replied"; }).length
    };
  }

  function isAllSelected(filtered) {
    if (!filtered.length) return false;
    return filtered.every(function (task) {
      return state.selectedTaskIds.indexOf(task.id) !== -1;
    });
  }

  function totalPages() {
    return Math.max(1, Math.ceil(Number(state.total || 0) / state.pageSize));
  }

  function syncBodyOverflow() {
    if (state.drawerVisible || state.batchCreateModalVisible) {
      document.body.style.overflow = "hidden";
    } else {
      document.body.style.overflow = "";
    }
  }

  function fillSelectOptions(selectEl, optionsHtml) {
    if (!selectEl) return;
    selectEl.innerHTML = optionsHtml;
  }

  function mailAccountOptionsHtml(includeEmpty, emptyLabel, selectedId) {
    var html = includeEmpty
      ? '<option value="">' + escapeHtml(emptyLabel || "请选择发送邮箱") + "</option>"
      : "";
    state.mailAccounts.forEach(function (account) {
      var selected =
        selectedId != null && String(selectedId) === String(account.id) ? " selected" : "";
      html +=
        '<option value="' +
        escapeHtml(account.id) +
        '"' +
        selected +
        ">" +
        escapeHtml(account.account_name) +
        "（" +
        escapeHtml(account.email) +
        "）</option>";
    });
    return html;
  }

  function renderSceneTabs() {
    el.sceneTabs.innerHTML = SCENE_TABS.map(function (item) {
      var active = state.filters.scene === item.value ? " is-active" : "";
      return (
        '<button type="button" class="task-scene-tab' +
        active +
        '" data-scene="' +
        escapeHtml(item.value) +
        '">' +
        escapeHtml(item.label) +
        "</button>"
      );
    }).join("");
  }

  function renderStatusTabs() {
    el.statusTabs.innerHTML = STATUS_TABS.map(function (item) {
      var active = state.filters.status === item.value ? " is-active" : "";
      return (
        '<button type="button" class="task-status-tab' +
        active +
        '" data-status="' +
        escapeHtml(item.value) +
        '">' +
        escapeHtml(item.label) +
        "</button>"
      );
    }).join("");
  }

  function renderMailSelects() {
    fillSelectOptions(
      el.bulkMailAccountId,
      mailAccountOptionsHtml(true, "选择批量发件箱", state.bulkMailAccountId)
    );
    el.bulkMailAccountId.disabled = !!(state.mailLoading || state.batchAssigning);

    fillSelectOptions(
      el.batchMailAccountId,
      mailAccountOptionsHtml(true, "请选择发送邮箱", state.batchCreateForm.mail_account_id)
    );
  }

  function renderBatchFormStatic() {
    fillSelectOptions(
      el.batchSceneKey,
      SCENE_TABS.map(function (item) {
        var selected = state.batchCreateForm.scene_key === item.value ? " selected" : "";
        return (
          '<option value="' +
          escapeHtml(item.value) +
          '"' +
          selected +
          ">" +
          escapeHtml(item.label) +
          "</option>"
        );
      }).join("")
    );

    fillSelectOptions(
      el.batchCustomerSource,
      BATCH_SOURCES.map(function (item) {
        var selected = state.batchCreateForm.customer_source === item.value ? " selected" : "";
        return (
          '<option value="' +
          escapeHtml(item.value) +
          '"' +
          selected +
          ">" +
          escapeHtml(item.label) +
          "</option>"
        );
      }).join("")
    );

    el.batchLimit.value = String(state.batchCreateForm.limit || 10);
    el.batchRemark.value = state.batchCreateForm.remark || "";
    renderMailSelects();
  }

  function renderStats() {
    var stats = computeStats();
    setText(el.statTotal, String(stats.total));
    setText(el.statDraft, String(stats.draft));
    setText(el.statPending, String(stats.pending));
    setText(el.statSent, String(stats.sent));
    setText(el.statFailed, String(stats.failed));
    setText(el.statReplied, String(stats.replied));
  }

  function renderPager() {
    var pages = totalPages();
    var showPager = Number(state.total || 0) > state.pageSize;
    show(el.taskPager, showPager && !state.loading);
    if (!showPager) return;
    setText(
      el.taskPagerInfo,
      "共 " + state.total + " 条，第 " + state.page + " / " + pages + " 页（每页 " + state.pageSize + "）"
    );
    el.btnPrevPage.disabled = state.page <= 1 || state.loading;
    el.btnNextPage.disabled = state.page >= pages || state.loading;
  }

  function renderBatchActions() {
    var filtered = getFilteredTasks();
    el.chkSelectAll.checked = isAllSelected(filtered);
    el.btnBatchApplyMail.disabled = !!(state.batchAssigning || !state.selectedTaskIds.length);
    el.btnBatchApplyMail.textContent = state.batchAssigning ? "应用中..." : "批量应用邮箱";
    el.btnBatchSend.disabled = !!state.batchSending;
    el.btnBatchSend.textContent = state.batchSending ? "批量发送中..." : "批量发送";
    el.btnConfirmBatchCreate.disabled = !!state.batchCreating;
    el.btnConfirmBatchCreate.textContent = state.batchCreating ? "生成中..." : "确认生成";
    el.bulkMailAccountId.disabled = !!(state.mailLoading || state.batchAssigning);
  }

  function renderTable() {
    var filtered = getFilteredTasks();

    show(el.taskLoading, !!state.loading);
    show(el.taskTableBody, !state.loading && filtered.length > 0);
    show(el.taskEmpty, !state.loading && filtered.length === 0);

    setText(el.taskEmptyTitle, "当前暂无" + getSceneLabel(state.filters.scene) + "任务");

    if (state.loading || !filtered.length) {
      el.taskTableBody.innerHTML = "";
      renderPager();
      renderBatchActions();
      return;
    }

    el.taskTableBody.innerHTML = filtered
      .map(function (task) {
        var checked = state.selectedTaskIds.indexOf(task.id) !== -1 ? " checked" : "";
        var sending = state.sendingTaskIds.indexOf(task.id) !== -1;
        var reviewClass =
          task.review_status === "pending" ? "task-pill--warn" : "task-pill--ok";
        var sendClass =
          task.send_status === "sent"
            ? "task-pill--ok"
            : task.send_status === "failed"
              ? "task-pill--danger"
              : "task-pill--muted";
        var replyClass =
          task.reply_status === "replied" ? "task-pill--ok" : "task-pill--muted";

        return (
          '<div class="task-table task-table--row" data-task-id="' +
          escapeHtml(task.id) +
          '">' +
          '<div class="task-col task-col--check">' +
          '<input type="checkbox" data-act="toggle" data-id="' +
          escapeHtml(task.id) +
          '"' +
          checked +
          " />" +
          "</div>" +
          '<div class="task-col task-col--company">' +
          '<div class="task-company-name">' +
          escapeHtml(task.company_name) +
          "</div>" +
          '<div class="task-company-meta">' +
          "<span>" +
          escapeHtml(task.contact_name || "未填写联系人") +
          "</span>" +
          "<span>" +
          escapeHtml(task.email || "暂无邮箱") +
          "</span>" +
          '<span class="task-owner-mini">负责人：' +
          escapeHtml(task.owner_name || "待分配") +
          "</span>" +
          "</div></div>" +
          '<div class="task-col task-col--subject">' +
          '<div class="task-subject">' +
          escapeHtml(task.subject) +
          "</div>" +
          '<div class="task-stage">场景：' +
          escapeHtml(getSceneLabel(task.scene_key)) +
          "</div></div>" +
          '<div class="task-col task-col--status"><div class="task-status-list">' +
          '<span class="task-pill ' +
          reviewClass +
          '">审核：' +
          escapeHtml(task.review_status) +
          "</span>" +
          '<span class="task-pill ' +
          sendClass +
          '">发送：' +
          escapeHtml(task.send_status) +
          "</span>" +
          '<span class="task-pill ' +
          replyClass +
          '">回复：' +
          escapeHtml(task.reply_status) +
          "</span>" +
          "</div></div>" +
          '<div class="task-col task-col--meta">' +
          '<div class="task-meta-time">' +
          escapeHtml(task.updated_at || "--") +
          "</div>" +
          '<div class="task-meta-open">打开 ' +
          escapeHtml(task.open_count || 0) +
          " 次 / Level " +
          escapeHtml(task.open_level || 0) +
          "</div>" +
          '<div class="task-meta-mailbox">发件箱：' +
          escapeHtml(getMailAccountLabel(task.mail_account_id)) +
          "</div></div>" +
          '<div class="task-col task-col--actions"><div class="task-row-actions">' +
          '<button type="button" class="task-row-btn" data-act="view" data-id="' +
          escapeHtml(task.id) +
          '">查看</button>' +
          '<button type="button" class="task-row-btn" data-act="edit" data-id="' +
          escapeHtml(task.id) +
          '">编辑</button>' +
          '<button type="button" class="task-row-btn" data-act="approve" data-id="' +
          escapeHtml(task.id) +
          '">审核</button>' +
          '<button type="button" class="task-row-btn task-row-btn--primary" data-act="send" data-id="' +
          escapeHtml(task.id) +
          '"' +
          (sending ? " disabled" : "") +
          ">" +
          (sending ? "发送中..." : "发送") +
          "</button>" +
          '<button type="button" class="task-row-btn task-row-btn--danger" data-act="delete" data-id="' +
          escapeHtml(task.id) +
          '">删除</button>' +
          "</div></div></div>"
        );
      })
      .join("");

    renderPager();
    renderBatchActions();
  }

  function renderDrawer() {
    var task = state.activeTask || {};
    var visible = !!state.drawerVisible;

    show(el.drawerBackdrop, visible);
    if (visible) el.taskDrawer.classList.add("is-open");
    else el.taskDrawer.classList.remove("is-open");

    setText(el.drawerTitle, task.company_name || "未选择任务");
    setText(
      el.drawerDesc,
      (task.contact_name || "未填写联系人") + (task.email ? " · " + task.email : "")
    );

    if (!visible) {
      el.drawerBody.innerHTML = "";
      el.drawerFooter.innerHTML = "";
      return;
    }

    var ownerOptionsHtml =
      '<option value="">待分配</option>' +
      '<option value="' +
      escapeHtml(getCurrentUserName()) +
      '"' +
      (state.ownerDraft === getCurrentUserName() ? " selected" : "") +
      ">" +
      escapeHtml(getCurrentUserName()) +
      "</option>";

    state.ownerOptions.forEach(function (owner) {
      if (owner === getCurrentUserName()) return;
      ownerOptionsHtml +=
        '<option value="' +
        escapeHtml(owner) +
        '"' +
        (state.ownerDraft === owner ? " selected" : "") +
        ">" +
        escapeHtml(owner) +
        "</option>";
    });

    var subjectBlock = state.isEditMode
      ? '<div class="task-drawer-card"><input id="editSubject" type="text" class="task-edit-input" placeholder="请输入邮件主题" value="' +
        escapeHtml(state.editForm.subject) +
        '" /></div>'
      : '<div class="task-drawer-card">' +
        escapeHtml(task.subject || "暂无主题") +
        "</div>";

    var bodyBlock = state.isEditMode
      ? '<div class="task-drawer-card"><textarea id="editBody" class="task-edit-textarea" placeholder="请输入邮件正文">' +
        escapeHtml(state.editForm.body) +
        "</textarea></div>"
      : '<div class="task-drawer-card task-drawer-card--body">' +
        escapeHtml(task.body || "暂无正文") +
        "</div>";

    var timelineHtml = "";
    if (state.timelineLoading) {
      timelineHtml = '<div class="task-drawer-card">正在加载事件时间轴...</div>';
    } else if (state.activeTaskEvents.length) {
      timelineHtml =
        '<div class="task-timeline">' +
        state.activeTaskEvents
          .map(function (eventItem) {
            return (
              '<div class="task-timeline__item">' +
              '<div class="task-timeline__dot"></div>' +
              '<div class="task-timeline__content">' +
              '<div class="task-timeline__title">' +
              escapeHtml(eventItem.title) +
              "</div>" +
              '<div class="task-timeline__desc">' +
              escapeHtml(eventItem.desc || "--") +
              "</div>" +
              '<div class="task-timeline__time">' +
              escapeHtml(eventItem.time || "--") +
              "</div>" +
              "</div></div>"
            );
          })
          .join("") +
        "</div>";
    } else {
      timelineHtml = '<div class="task-drawer-card">暂无事件时间轴</div>';
    }

    var sending =
      task.id != null && state.sendingTaskIds.indexOf(task.id) !== -1;

    el.drawerBody.innerHTML =
      '<section class="task-drawer-section">' +
      '<h4 class="task-drawer-section__title">客户信息</h4>' +
      '<div class="task-drawer-card">' +
      '<div class="task-drawer-line"><strong>公司：</strong>' +
      escapeHtml(task.company_name || "--") +
      "</div>" +
      '<div class="task-drawer-line"><strong>联系人：</strong>' +
      escapeHtml(task.contact_name || "--") +
      "</div>" +
      '<div class="task-drawer-line"><strong>邮箱：</strong>' +
      escapeHtml(task.email || "--") +
      "</div>" +
      '<div class="task-drawer-line"><strong>场景：</strong>' +
      escapeHtml(getSceneLabel(task.scene_key)) +
      "</div>" +
      '<div class="task-drawer-line"><strong>负责人：</strong>' +
      escapeHtml(task.owner_name || "待分配") +
      "</div>" +
      '<div class="task-drawer-line task-drawer-line--form">' +
      '<select class="task-edit-select" id="ownerDraft">' +
      ownerOptionsHtml +
      "</select>" +
      '<button type="button" class="task-action-btn" id="btnApplyOwner">应用负责人</button>' +
      "</div></div></section>" +
      '<section class="task-drawer-section">' +
      '<h4 class="task-drawer-section__title">发送设置</h4>' +
      '<div class="task-drawer-card">' +
      '<div class="task-drawer-line"><strong>当前发件箱：</strong>' +
      escapeHtml(getMailAccountLabel(task.mail_account_id)) +
      "</div>" +
      '<div class="task-drawer-line task-drawer-line--form">' +
      '<select class="task-edit-select" id="activeMailAccountId">' +
      mailAccountOptionsHtml(true, "请选择发送邮箱", task.mail_account_id) +
      "</select>" +
      "</div></div></section>" +
      '<section class="task-drawer-section">' +
      '<h4 class="task-drawer-section__title">邮件主题</h4>' +
      subjectBlock +
      "</section>" +
      '<section class="task-drawer-section">' +
      '<h4 class="task-drawer-section__title">邮件正文</h4>' +
      bodyBlock +
      "</section>" +
      '<section class="task-drawer-section">' +
      '<h4 class="task-drawer-section__title">状态记录</h4>' +
      '<div class="task-drawer-card">' +
      '<div class="task-drawer-line"><strong>审核状态：</strong>' +
      escapeHtml(task.review_status || "--") +
      "</div>" +
      '<div class="task-drawer-line"><strong>发送状态：</strong>' +
      escapeHtml(task.send_status || "--") +
      "</div>" +
      '<div class="task-drawer-line"><strong>回复状态：</strong>' +
      escapeHtml(task.reply_status || "--") +
      "</div>" +
      '<div class="task-drawer-line"><strong>打开次数：</strong>' +
      escapeHtml(task.open_count || 0) +
      "</div>" +
      '<div class="task-drawer-line"><strong>首次打开：</strong>' +
      escapeHtml(task.first_opened_at || "--") +
      "</div>" +
      '<div class="task-drawer-line"><strong>最近打开：</strong>' +
      escapeHtml(task.last_opened_at || "--") +
      "</div>" +
      '<div class="task-drawer-line"><strong>电话次数：</strong>' +
      escapeHtml(task.call_count || 0) +
      "</div>" +
      '<div class="task-drawer-line"><strong>WhatsApp 次数：</strong>' +
      escapeHtml(task.wechat_count || 0) +
      "</div>" +
      '<div class="task-drawer-line"><strong>错误信息：</strong>' +
      escapeHtml(task.error_message || "--") +
      "</div>" +
      '<div class="task-drawer-line"><strong>更新时间：</strong>' +
      escapeHtml(task.updated_at || "--") +
      "</div></div></section>" +
      '<section class="task-drawer-section">' +
      '<h4 class="task-drawer-section__title">事件时间轴</h4>' +
      timelineHtml +
      "</section>";

    if (!state.isEditMode) {
      el.drawerFooter.innerHTML =
        '<button type="button" class="task-action-btn" id="btnStartEdit">编辑正文</button>' +
        '<button type="button" class="task-action-btn" id="btnApproveActive">审核通过</button>' +
        '<button type="button" class="task-action-btn task-action-btn--primary" id="btnSendActive"' +
        (sending ? " disabled" : "") +
        ">" +
        (sending ? "发送中..." : "立即发送") +
        "</button>";
    } else {
      el.drawerFooter.innerHTML =
        '<button type="button" class="task-action-btn" id="btnCancelEdit">取消</button>' +
        '<button type="button" class="task-action-btn task-action-btn--primary" id="btnSaveContent">保存内容</button>';
    }

    bindDrawerEvents();
  }

  function renderBatchModal() {
    var visible = !!state.batchCreateModalVisible;
    show(el.batchCreateBackdrop, visible);
    if (visible) el.batchCreateModal.classList.add("is-open");
    else el.batchCreateModal.classList.remove("is-open");
    if (visible) renderBatchFormStatic();
    renderBatchActions();
  }

  function render() {
    renderSceneTabs();
    renderStatusTabs();
    renderStats();
    renderMailSelects();
    renderTable();
    renderDrawer();
    renderBatchModal();
    syncBodyOverflow();
  }

  function findTask(id) {
    return state.tasks.find(function (item) {
      return String(item.id) === String(id);
    });
  }

  function updateTaskById(taskId, patch) {
    var index = state.tasks.findIndex(function (item) {
      return item.id === taskId;
    });
    if (index === -1) return null;

    var updated = Object.assign({}, state.tasks[index], patch, {
      updated_at: patch.updated_at || nowText()
    });
    state.tasks[index] = updated;

    if (state.activeTask && state.activeTask.id === taskId) {
      state.activeTask = Object.assign({}, updated);
      if (!state.isEditMode) {
        state.editForm.subject = updated.subject || "";
        state.editForm.body = updated.body || "";
      }
    }
    return updated;
  }

  async function fetchOwnerOptions() {
    try {
      var resp = await requestJson("/api/customers/owner-options");
      var owners =
        resp && resp.data && Array.isArray(resp.data.owners) ? resp.data.owners : [];
      var set = {};
      var list = [];
      [getCurrentUserName()].concat(owners).forEach(function (name) {
        if (!name || set[name]) return;
        set[name] = true;
        list.push(name);
      });
      state.ownerOptions = list;
    } catch (error) {
      state.ownerOptions = [getCurrentUserName()];
    }
  }

  async function fetchMailAccounts() {
    state.mailLoading = true;
    renderMailSelects();
    try {
      var data = await requestJson(API_BASE + "/mail-accounts/active");
      state.mailAccounts = data && Array.isArray(data.data) ? data.data : [];
      if (!state.batchCreateForm.mail_account_id && state.mailAccounts.length) {
        state.batchCreateForm.mail_account_id = state.mailAccounts[0].id;
      }
      if (!state.bulkMailAccountId && state.mailAccounts.length) {
        state.bulkMailAccountId = state.mailAccounts[0].id;
      }
    } catch (error) {
      console.error("加载发件箱失败：", error);
      state.mailAccounts = [];
      alert(error.message || "加载发件箱失败");
    } finally {
      state.mailLoading = false;
      renderMailSelects();
    }
  }

  async function fetchTasks(targetPage) {
    if (typeof targetPage === "number") state.page = targetPage;
    state.loading = true;
    state.errorMessage = "";
    renderTable();

    try {
      var params = new URLSearchParams({
        page: String(state.page),
        page_size: String(state.pageSize)
      });
      if (state.filters.scene) params.set("scene_key", state.filters.scene);
      if (state.filters.status && state.filters.status !== "all") {
        params.set("status", state.filters.status);
      }
      if (state.filters.date) params.set("date", state.filters.date);
      if (state.filters.keyword) params.set("keyword", state.filters.keyword);
      if (state.filters.openLevel !== "") params.set("open_level", state.filters.openLevel);
      if (state.filters.hasCalled !== "") {
        params.set("has_called", state.filters.hasCalled === "1" ? "true" : "false");
      }
      if (state.filters.hasWechat !== "") {
        params.set("has_wechat_added", state.filters.hasWechat === "1" ? "true" : "false");
      }
      if (state.filters.ownerScope === "mine") {
        params.set("owner_name", getCurrentUserName());
      }
      if (state.filters.ownerScope === "unassigned") {
        params.set("unassigned_only", "true");
      }

      var data = await requestJson(API_BASE + "/outreach/tasks?" + params.toString());
      var items =
        data && data.data && Array.isArray(data.data.items) ? data.data.items : [];
      state.tasks = items.map(mapTaskItem);
      state.total = Number((data && data.data && data.data.total) || 0);

      var visibleIds = {};
      state.tasks.forEach(function (item) {
        visibleIds[item.id] = true;
      });
      state.selectedTaskIds = state.selectedTaskIds.filter(function (id) {
        return !!visibleIds[id];
      });

      if (state.activeTask && state.activeTask.id) {
        var latest = findTask(state.activeTask.id);
        if (latest) {
          state.activeTask = Object.assign({}, latest);
          if (!state.isEditMode) {
            state.editForm.subject = latest.subject || "";
            state.editForm.body = latest.body || "";
          }
        }
      }
    } catch (error) {
      console.error("加载任务列表失败：", error);
      state.errorMessage = error.message || "加载任务列表失败";
      state.tasks = [];
      state.total = 0;
    } finally {
      state.loading = false;
      renderStats();
      renderTable();
      if (state.drawerVisible) renderDrawer();
    }
  }

  function resetBatchCreateForm() {
    state.batchCreateForm = {
      scene_key: state.filters.scene || "first_touch",
      customer_source: "current_scene_customers",
      mail_account_id: state.mailAccounts.length ? state.mailAccounts[0].id : null,
      limit: 10,
      remark: "",
      force_regenerate: false
    };
  }

  function openBatchCreateModal() {
    resetBatchCreateForm();
    state.batchCreateModalVisible = true;
    renderBatchModal();
    syncBodyOverflow();
  }

  function closeBatchCreateModal() {
    state.batchCreateModalVisible = false;
    resetBatchCreateForm();
    renderBatchModal();
    syncBodyOverflow();
  }

  async function batchCreateTasks() {
    var limit = Number(state.batchCreateForm.limit || 0);
    if (!state.batchCreateForm.scene_key) {
      alert("请选择触达场景");
      return;
    }
    if (!state.batchCreateForm.customer_source) {
      alert("请选择客户来源");
      return;
    }
    if (!state.batchCreateForm.mail_account_id) {
      alert("请选择发送邮箱");
      return;
    }
    if (!limit || limit < 1) {
      alert("请输入正确的生成数量");
      return;
    }

    state.batchCreating = true;
    renderBatchActions();
    try {
      var resp = await requestJson(API_BASE + "/outreach/tasks/batch-generate", {
        method: "POST",
        body: JSON.stringify({
          scene_key: state.batchCreateForm.scene_key,
          customer_source: state.batchCreateForm.customer_source,
          mail_account_id: state.batchCreateForm.mail_account_id,
          limit: limit,
          force_regenerate: !!state.batchCreateForm.force_regenerate,
          remark: state.batchCreateForm.remark || ""
        })
      });
      var result = (resp && resp.data) || {};
      state.filters.scene = state.batchCreateForm.scene_key;
      closeBatchCreateModal();
      await fetchTasks(1);
      alert(
        "批量生成完成：命中 " +
          (result.total || 0) +
          " 个客户，新建 " +
          (result.created || 0) +
          " 条，更新 " +
          (result.updated || 0) +
          " 条，跳过 " +
          (result.skipped || 0) +
          " 条，失败 " +
          (result.failed || 0) +
          " 条"
      );
    } catch (error) {
      console.error("批量生成开发信失败：", error);
      alert(error.message || "批量生成开发信失败");
    } finally {
      state.batchCreating = false;
      renderBatchActions();
    }
  }

  function toggleTask(id) {
    var idx = state.selectedTaskIds.indexOf(id);
    if (idx !== -1) state.selectedTaskIds.splice(idx, 1);
    else state.selectedTaskIds.push(id);
    renderTable();
  }

  function toggleSelectAll() {
    var filtered = getFilteredTasks();
    if (isAllSelected(filtered)) {
      var visible = {};
      filtered.forEach(function (item) {
        visible[item.id] = true;
      });
      state.selectedTaskIds = state.selectedTaskIds.filter(function (id) {
        return !visible[id];
      });
    } else {
      var mergedIds = state.selectedTaskIds.slice();
      filtered.forEach(function (item) {
        if (mergedIds.indexOf(item.id) === -1) mergedIds.push(item.id);
      });
      state.selectedTaskIds = mergedIds;
    }
    renderTable();
  }

  async function loadTaskEvents(taskId) {
    if (!taskId) {
      state.activeTaskEvents = [];
      return;
    }
    state.timelineLoading = true;
    renderDrawer();
    try {
      var resp = await requestJson(API_BASE + "/outreach/tasks/" + taskId + "/events");
      var data = (resp && resp.data) || {};
      var emailEvents = Array.isArray(data.email_events) ? data.email_events : [];
      var interactionEvents = Array.isArray(data.interaction_events)
        ? data.interaction_events
        : [];
      state.activeTaskEvents = emailEvents
        .map(function (item) {
          return {
            type: item.event_type || "event",
            time: item.event_time || "",
            title:
              item.event_type === "opened"
                ? "邮件被打开"
                : item.event_type === "generated"
                  ? "任务已生成"
                  : item.event_type,
            desc: item.event_source || ""
          };
        })
        .concat(
          interactionEvents.map(function (item) {
            return {
              type: item.interaction_type || "interaction",
              time: item.created_at || "",
              title:
                item.interaction_type === "phone_called"
                  ? "已电话"
                  : item.interaction_type === "wechat_added"
                    ? "已加微信"
                    : item.interaction_type,
              desc: item.remark || ""
            };
          })
        )
        .sort(function (a, b) {
          return new Date(b.time || 0) - new Date(a.time || 0);
        });
    } catch (error) {
      console.error("加载任务事件失败：", error);
      state.activeTaskEvents = [];
    } finally {
      state.timelineLoading = false;
      renderDrawer();
    }
  }

  async function applyOwnerToActiveTask() {
    if (!state.activeTask || !state.activeTask.customer_id) return;
    var ownerEl = $("ownerDraft");
    state.ownerDraft = ownerEl ? ownerEl.value : state.ownerDraft;
    await requestJson("/api/customers/assign-owner", {
      method: "POST",
      body: JSON.stringify({
        customer_ids: [state.activeTask.customer_id],
        owner_name: state.ownerDraft || null,
        assigned_by: getCurrentUserName(),
        sync_tasks: true
      })
    });
    state.tasks = state.tasks.map(function (item) {
      if (item.customer_id === state.activeTask.customer_id) {
        return Object.assign({}, item, { owner_name: state.ownerDraft || "" });
      }
      return item;
    });
    state.activeTask = Object.assign({}, state.activeTask, {
      owner_name: state.ownerDraft || ""
    });
    await fetchOwnerOptions();
    render();
    alert("负责人已更新为：" + (state.ownerDraft || "待分配"));
  }

  async function openDrawer(task, startEdit) {
    state.activeTask = Object.assign({}, task);
    state.ownerDraft = task.owner_name || "";
    state.isEditMode = !!startEdit;
    state.editForm.subject = task.subject || "";
    state.editForm.body = task.body || "";
    state.drawerVisible = true;
    renderDrawer();
    syncBodyOverflow();
    await loadTaskEvents(task.id);
  }

  function closeDrawer() {
    state.drawerVisible = false;
    state.activeTask = null;
    state.activeTaskEvents = [];
    state.ownerDraft = "";
    state.isEditMode = false;
    state.editForm.subject = "";
    state.editForm.body = "";
    renderDrawer();
    syncBodyOverflow();
  }

  function startEditTask() {
    if (!state.activeTask || !state.activeTask.id) return;
    state.isEditMode = true;
    state.editForm.subject = state.activeTask.subject || "";
    state.editForm.body = state.activeTask.body || "";
    renderDrawer();
  }

  function cancelEditTask() {
    state.isEditMode = false;
    state.editForm.subject = (state.activeTask && state.activeTask.subject) || "";
    state.editForm.body = (state.activeTask && state.activeTask.body) || "";
    renderDrawer();
  }

  async function saveTaskContent() {
    if (!state.activeTask || !state.activeTask.id) return;
    var subjectEl = $("editSubject");
    var bodyEl = $("editBody");
    var subject = subjectEl ? String(subjectEl.value || "").trim() : "";
    var body = bodyEl ? String(bodyEl.value || "").trim() : "";
    state.editForm.subject = subject;
    state.editForm.body = body;

    state.saving = true;
    try {
      var resp = await requestJson(API_BASE + "/outreach/tasks/" + state.activeTask.id, {
        method: "PUT",
        body: JSON.stringify({ subject: subject, body: body })
      });
      var updated = mapTaskItem(resp.data);
      updateTaskById(updated.id, updated);
      state.isEditMode = false;
      render();
    } catch (error) {
      console.error("保存任务内容失败：", error);
      alert(error.message || "保存任务内容失败");
    } finally {
      state.saving = false;
    }
  }

  async function updateActiveTaskMailAccount() {
    if (!state.activeTask || !state.activeTask.id) return;
    var select = $("activeMailAccountId");
    var value = select && select.value ? Number(select.value) : null;
    if (select && select.value === "") value = null;
    state.activeTask.mail_account_id = value;

    state.saving = true;
    try {
      var resp = await requestJson(API_BASE + "/outreach/tasks/" + state.activeTask.id, {
        method: "PUT",
        body: JSON.stringify({ mail_account_id: value })
      });
      var updated = mapTaskItem(resp.data);
      updateTaskById(updated.id, updated);
      render();
    } catch (error) {
      console.error("更新发送邮箱失败：", error);
      alert(error.message || "更新发送邮箱失败");
    } finally {
      state.saving = false;
    }
  }

  async function approveTask(task) {
    if (!task || !task.id) return;
    try {
      var resp = await requestJson(API_BASE + "/outreach/tasks/" + task.id, {
        method: "PUT",
        body: JSON.stringify({ review_status: "approved" })
      });
      var updated = mapTaskItem(resp.data);
      updateTaskById(updated.id, updated);
      render();
    } catch (error) {
      console.error("审核任务失败：", error);
      alert(error.message || "审核任务失败");
    }
  }

  async function sendTask(task) {
    if (!task || !task.id) return;
    var current = findTask(task.id) || task;
    if (!current.mail_account_id) {
      alert("请先选择发送邮箱");
      return;
    }
    if (state.sendingTaskIds.indexOf(task.id) !== -1) return;

    state.sendingTaskIds.push(task.id);
    render();
    try {
      var resp = await requestJson(API_BASE + "/outreach/tasks/" + task.id + "/send", {
        method: "POST"
      });
      var updated = mapTaskItem(resp.data);
      updateTaskById(updated.id, updated);
      alert("任务发送成功");
    } catch (error) {
      console.error("发送任务失败：", error);
      alert(error.message || "发送任务失败");
    } finally {
      state.sendingTaskIds = state.sendingTaskIds.filter(function (id) {
        return id !== task.id;
      });
      render();
    }
  }

  async function deleteTask(taskId) {
    if (!taskId) return;
    if (!window.confirm("确认删除这条开发信任务吗？")) return;

    try {
      await requestJson(API_BASE + "/outreach/tasks/" + taskId, { method: "DELETE" });
      state.tasks = state.tasks.filter(function (item) {
        return item.id !== taskId;
      });
      state.selectedTaskIds = state.selectedTaskIds.filter(function (id) {
        return id !== taskId;
      });
      if (state.activeTask && state.activeTask.id === taskId) closeDrawer();
      render();
      alert("任务已删除");
    } catch (error) {
      console.error("删除任务失败：", error);
      alert(error.message || "删除任务失败");
    }
  }

  async function batchApplyMailAccount() {
    if (!state.selectedTaskIds.length) {
      alert("请先勾选任务");
      return;
    }
    if (!state.bulkMailAccountId) {
      alert("请选择批量发件箱");
      return;
    }

    state.batchAssigning = true;
    renderBatchActions();
    try {
      var resp = await requestJson(API_BASE + "/outreach/tasks/batch-assign-mail-account", {
        method: "POST",
        body: JSON.stringify({
          task_ids: state.selectedTaskIds,
          mail_account_id: state.bulkMailAccountId
        })
      });
      await fetchTasks();
      var updatedCount = Number(
        (resp && resp.data && resp.data.updated_count) || state.selectedTaskIds.length || 0
      );
      alert("批量应用邮箱成功，已更新 " + updatedCount + " 条任务");
    } catch (error) {
      console.error("批量应用邮箱失败：", error);
      alert(error.message || "批量应用邮箱失败");
    } finally {
      state.batchAssigning = false;
      renderBatchActions();
    }
  }

  async function batchApprove() {
    if (!state.selectedTaskIds.length) return;
    var successCount = 0;
    var failCount = 0;
    for (var i = 0; i < state.selectedTaskIds.length; i++) {
      var taskId = state.selectedTaskIds[i];
      try {
        var resp = await requestJson(API_BASE + "/outreach/tasks/" + taskId, {
          method: "PUT",
          body: JSON.stringify({ review_status: "approved" })
        });
        updateTaskById(resp.data.id, mapTaskItem(resp.data));
        successCount += 1;
      } catch (error) {
        failCount += 1;
        console.error("批量审核失败 task_id=" + taskId + ":", error);
      }
    }
    render();
    alert("批量审核完成：成功 " + successCount + " 条，失败 " + failCount + " 条");
  }

  async function batchSend() {
    if (!state.selectedTaskIds.length) return;
    var invalidTasks = state.tasks.filter(function (task) {
      return state.selectedTaskIds.indexOf(task.id) !== -1 && !task.mail_account_id;
    });
    if (invalidTasks.length) {
      alert("存在未选择发送邮箱的任务，请先补齐发件箱");
      return;
    }

    state.batchSending = true;
    renderBatchActions();
    var successCount = 0;
    var failCount = 0;
    try {
      for (var i = 0; i < state.selectedTaskIds.length; i++) {
        var taskId = state.selectedTaskIds[i];
        try {
          var resp = await requestJson(API_BASE + "/outreach/tasks/" + taskId + "/send", {
            method: "POST"
          });
          updateTaskById(resp.data.id, mapTaskItem(resp.data));
          successCount += 1;
        } catch (error) {
          failCount += 1;
          console.error("批量发送失败 task_id=" + taskId + ":", error);
        }
      }
      alert("批量发送完成：成功 " + successCount + " 条，失败 " + failCount + " 条");
    } finally {
      state.batchSending = false;
      render();
    }
  }

  async function batchDelete() {
    if (!state.selectedTaskIds.length) return;
    if (!window.confirm("确认删除选中的 " + state.selectedTaskIds.length + " 条任务吗？")) {
      return;
    }
    try {
      var resp = await requestJson(API_BASE + "/outreach/tasks/batch-delete", {
        method: "POST",
        body: JSON.stringify({ task_ids: state.selectedTaskIds })
      });
      var deletedIds =
        resp && resp.data && Array.isArray(resp.data.deleted_task_ids)
          ? resp.data.deleted_task_ids
          : [];
      var deletedSet = {};
      deletedIds.forEach(function (id) {
        deletedSet[id] = true;
      });
      state.tasks = state.tasks.filter(function (task) {
        return !deletedSet[task.id];
      });
      state.selectedTaskIds = [];
      if (state.activeTask && state.activeTask.id && deletedSet[state.activeTask.id]) {
        closeDrawer();
      }
      render();
      alert(
        "已删除 " +
          ((resp && resp.data && resp.data.deleted_count) || deletedIds.length || 0) +
          " 条任务"
      );
    } catch (error) {
      console.error("批量删除任务失败：", error);
      alert(error.message || "批量删除任务失败");
    }
  }

  function readFiltersFromDom() {
    state.filters.keyword = el.filterKeyword.value || "";
    state.filters.date = el.filterDate.value || "";
    state.filters.ownerScope = el.filterOwnerScope.value || "all";
    state.filters.openLevel = el.filterOpenLevel.value || "";
    state.filters.hasCalled = el.filterHasCalled.value || "";
    state.filters.hasWechat = el.filterHasWechat.value || "";
  }

  function readBatchFormFromDom() {
    state.batchCreateForm.scene_key = el.batchSceneKey.value || "first_touch";
    state.batchCreateForm.customer_source =
      el.batchCustomerSource.value || "current_scene_customers";
    state.batchCreateForm.mail_account_id = el.batchMailAccountId.value
      ? Number(el.batchMailAccountId.value)
      : null;
    state.batchCreateForm.limit = Number(el.batchLimit.value || 0);
    state.batchCreateForm.remark = el.batchRemark.value || "";
  }

  function bindDrawerEvents() {
    var btnApplyOwner = $("btnApplyOwner");
    if (btnApplyOwner) {
      btnApplyOwner.onclick = function () {
        applyOwnerToActiveTask();
      };
    }
    var mailSelect = $("activeMailAccountId");
    if (mailSelect) {
      mailSelect.onchange = function () {
        updateActiveTaskMailAccount();
      };
    }
    var btnStartEdit = $("btnStartEdit");
    if (btnStartEdit) {
      btnStartEdit.onclick = function () {
        startEditTask();
      };
    }
    var btnApproveActive = $("btnApproveActive");
    if (btnApproveActive) {
      btnApproveActive.onclick = function () {
        approveTask(state.activeTask);
      };
    }
    var btnSendActive = $("btnSendActive");
    if (btnSendActive) {
      btnSendActive.onclick = function () {
        sendTask(state.activeTask);
      };
    }
    var btnCancelEdit = $("btnCancelEdit");
    if (btnCancelEdit) {
      btnCancelEdit.onclick = function () {
        cancelEditTask();
      };
    }
    var btnSaveContent = $("btnSaveContent");
    if (btnSaveContent) {
      btnSaveContent.onclick = function () {
        saveTaskContent();
      };
    }
  }

  function onFilterChanged(refetch) {
    readFiltersFromDom();
    state.page = 1;
    if (refetch) fetchTasks(1);
    else renderTable();
  }

  function cacheElements() {
    el = {
      sceneTabs: $("sceneTabs"),
      statusTabs: $("statusTabs"),
      filterKeyword: $("filterKeyword"),
      filterDate: $("filterDate"),
      filterOwnerScope: $("filterOwnerScope"),
      filterOpenLevel: $("filterOpenLevel"),
      filterHasCalled: $("filterHasCalled"),
      filterHasWechat: $("filterHasWechat"),
      chkSelectAll: $("chkSelectAll"),
      bulkMailAccountId: $("bulkMailAccountId"),
      btnBatchApplyMail: $("btnBatchApplyMail"),
      btnBatchApprove: $("btnBatchApprove"),
      btnBatchSend: $("btnBatchSend"),
      btnBatchDelete: $("btnBatchDelete"),
      taskLoading: $("taskLoading"),
      taskTableBody: $("taskTableBody"),
      taskEmpty: $("taskEmpty"),
      taskEmptyTitle: $("taskEmptyTitle"),
      taskPager: $("taskPager"),
      taskPagerInfo: $("taskPagerInfo"),
      btnPrevPage: $("btnPrevPage"),
      btnNextPage: $("btnNextPage"),
      statTotal: $("statTotal"),
      statDraft: $("statDraft"),
      statPending: $("statPending"),
      statSent: $("statSent"),
      statFailed: $("statFailed"),
      statReplied: $("statReplied"),
      drawerBackdrop: $("drawerBackdrop"),
      taskDrawer: $("taskDrawer"),
      drawerTitle: $("drawerTitle"),
      drawerDesc: $("drawerDesc"),
      drawerBody: $("drawerBody"),
      drawerFooter: $("drawerFooter"),
      btnCloseDrawer: $("btnCloseDrawer"),
      batchCreateBackdrop: $("batchCreateBackdrop"),
      batchCreateModal: $("batchCreateModal"),
      batchSceneKey: $("batchSceneKey"),
      batchCustomerSource: $("batchCustomerSource"),
      batchMailAccountId: $("batchMailAccountId"),
      batchLimit: $("batchLimit"),
      batchRemark: $("batchRemark"),
      btnCloseBatchCreate: $("btnCloseBatchCreate"),
      btnCancelBatchCreate: $("btnCancelBatchCreate"),
      btnConfirmBatchCreate: $("btnConfirmBatchCreate"),
      btnOpenBatchCreateTop: $("btnOpenBatchCreateTop"),
      btnOpenBatchCreateEmpty: $("btnOpenBatchCreateEmpty")
    };
  }

  function bind() {
    cacheElements();

    el.sceneTabs.addEventListener("click", function (event) {
      var btn = event.target.closest("[data-scene]");
      if (!btn) return;
      state.filters.scene = btn.getAttribute("data-scene") || "first_touch";
      state.page = 1;
      renderSceneTabs();
      fetchTasks(1);
    });

    el.statusTabs.addEventListener("click", function (event) {
      var btn = event.target.closest("[data-status]");
      if (!btn) return;
      state.filters.status = btn.getAttribute("data-status") || "all";
      state.page = 1;
      renderStatusTabs();
      fetchTasks(1);
    });

    el.filterKeyword.addEventListener("input", function () {
      window.clearTimeout(state.keywordTimer);
      state.keywordTimer = window.setTimeout(function () {
        onFilterChanged(true);
      }, 320);
    });

    el.filterDate.addEventListener("change", function () {
      onFilterChanged(true);
    });
    el.filterOwnerScope.addEventListener("change", function () {
      onFilterChanged(true);
    });
    el.filterOpenLevel.addEventListener("change", function () {
      onFilterChanged(true);
    });
    el.filterHasCalled.addEventListener("change", function () {
      onFilterChanged(true);
    });
    el.filterHasWechat.addEventListener("change", function () {
      onFilterChanged(true);
    });

    el.chkSelectAll.addEventListener("change", function () {
      toggleSelectAll();
    });

    el.bulkMailAccountId.addEventListener("change", function () {
      state.bulkMailAccountId = el.bulkMailAccountId.value
        ? Number(el.bulkMailAccountId.value)
        : null;
    });

    el.btnBatchApplyMail.addEventListener("click", function () {
      batchApplyMailAccount();
    });
    el.btnBatchApprove.addEventListener("click", function () {
      batchApprove();
    });
    el.btnBatchSend.addEventListener("click", function () {
      batchSend();
    });
    el.btnBatchDelete.addEventListener("click", function () {
      batchDelete();
    });

    el.taskTableBody.addEventListener("click", function (event) {
      var target = event.target.closest("button[data-act]");
      if (!target) return;
      var act = target.getAttribute("data-act");
      var idRaw = target.getAttribute("data-id");
      var idNum = Number(idRaw);
      var id = isNaN(idNum) ? idRaw : idNum;
      var task = findTask(id);
      if (!task) return;
      if (act === "view") openDrawer(task, false);
      else if (act === "edit") openDrawer(task, true);
      else if (act === "approve") approveTask(task);
      else if (act === "send") sendTask(task);
      else if (act === "delete") deleteTask(id);
    });

    el.taskTableBody.addEventListener("change", function (event) {
      var target = event.target;
      if (!target || target.getAttribute("data-act") !== "toggle") return;
      var idRaw = target.getAttribute("data-id");
      var idNum = Number(idRaw);
      var id = isNaN(idNum) ? idRaw : idNum;
      toggleTask(id);
    });

    el.btnPrevPage.addEventListener("click", function () {
      if (state.page > 1) fetchTasks(state.page - 1);
    });
    el.btnNextPage.addEventListener("click", function () {
      if (state.page < totalPages()) fetchTasks(state.page + 1);
    });

    el.btnCloseDrawer.addEventListener("click", closeDrawer);
    el.drawerBackdrop.addEventListener("click", closeDrawer);

    el.btnOpenBatchCreateTop.addEventListener("click", openBatchCreateModal);
    el.btnOpenBatchCreateEmpty.addEventListener("click", openBatchCreateModal);
    el.btnCloseBatchCreate.addEventListener("click", closeBatchCreateModal);
    el.btnCancelBatchCreate.addEventListener("click", closeBatchCreateModal);
    el.batchCreateBackdrop.addEventListener("click", closeBatchCreateModal);
    el.btnConfirmBatchCreate.addEventListener("click", function () {
      readBatchFormFromDom();
      batchCreateTasks();
    });

    ["batchSceneKey", "batchCustomerSource", "batchMailAccountId", "batchLimit", "batchRemark"].forEach(
      function (key) {
        el[key].addEventListener("change", readBatchFormFromDom);
        el[key].addEventListener("input", readBatchFormFromDom);
      }
    );
  }

  async function boot() {
    if (!ensureLoggedIn()) return;
    bind();
    render();
    await Promise.all([fetchMailAccounts(), fetchOwnerOptions(), fetchTasks(1)]);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }

  window.addEventListener("beforeunload", function () {
    document.body.style.overflow = "";
  });
})();
