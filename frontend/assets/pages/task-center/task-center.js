/**
 * [FILE ROLE NOTE] 任务中心主脚本
 * 功能: 负责任务列表、筛选、负责人筛选、打开分阶、任务详情抽屉联动。
 * 调用方: task-center.html
 * 依赖: 调用 /api/outreach/tasks*
 * 删除建议: 不能删；任务中心无法使用
 */
const { createApp } = Vue;

createApp({
  data() {
    return {
      apiBase: "/api",

      sceneTabs: [
        { label: "首次触达", value: "first_touch" },
        { label: "意向客户触达", value: "intent_followup" },
        { label: "高意向客户触达", value: "high_intent_followup" },
        { label: "沙龙邀约", value: "salon_invite" }
      ],

      statusTabs: [
        { label: "全部", value: "all" },
        { label: "草稿", value: "draft" },
        { label: "待审核", value: "pending" },
        { label: "已发送", value: "sent" },
        { label: "失败", value: "failed" },
        { label: "已打开", value: "opened" },
        { label: "已回复", value: "replied" }
      ],

      batchSources: [
        { label: "当前场景客户", value: "current_scene_customers" },
        { label: "已读客户", value: "opened_customers" },
        { label: "高意向客户", value: "high_intent_customers" },
        { label: "已回复客户", value: "replied_customers" }
      ],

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
      activeTask: {},
      isEditMode: false,
      editForm: {
        subject: "",
        body: ""
      },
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
      }
    };
  },

  computed: {
    filteredTasks() {
      const keyword = this.filters.keyword.trim().toLowerCase();
      const currentUserName = this.getCurrentUserName();

      return this.tasks.filter((task) => {
        const matchScene = this.filters.scene
          ? task.scene_key === this.filters.scene
          : true;

        let matchStatus = true;

        if (this.filters.status !== "all") {
          if (this.filters.status === "draft") {
            matchStatus = task.send_status === "draft";
          } else if (this.filters.status === "pending") {
            matchStatus = task.review_status === "pending";
          } else if (this.filters.status === "sent") {
            matchStatus = task.send_status === "sent";
          } else if (this.filters.status === "failed") {
            matchStatus = task.send_status === "failed";
          } else if (this.filters.status === "opened") {
            matchStatus = Number(task.open_count || 0) > 0;
          } else if (this.filters.status === "replied") {
            matchStatus = task.reply_status === "replied";
          }
        }

        const matchKeyword = keyword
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
              .includes(keyword)
          : true;

        const matchDate = this.filters.date
          ? String(task.updated_at || "").slice(0, 10) === this.filters.date
          : true;

        const matchOwnerScope = this.filters.ownerScope === "all"
          ? true
          : this.filters.ownerScope === "mine"
            ? (task.owner_name || "") === currentUserName
            : !task.owner_name;

        const matchOpenLevel = this.filters.openLevel === ""
          ? true
          : Number(task.open_level || 0) >= Number(this.filters.openLevel);

        const matchHasCalled = this.filters.hasCalled === ""
          ? true
          : (this.filters.hasCalled === "1" ? Number(task.call_count || 0) > 0 : Number(task.call_count || 0) === 0);

        const matchHasWechat = this.filters.hasWechat === ""
          ? true
          : (this.filters.hasWechat === "1" ? Number(task.wechat_count || 0) > 0 : Number(task.wechat_count || 0) === 0);

        return matchScene && matchStatus && matchKeyword && matchDate && matchOwnerScope && matchOpenLevel && matchHasCalled && matchHasWechat;
      });
    },

    isAllSelected() {
      if (!this.filteredTasks.length) return false;
      return this.filteredTasks.every((task) =>
        this.selectedTaskIds.includes(task.id)
      );
    },

    stats() {
      return {
        total: this.tasks.length,
        draft: this.tasks.filter((t) => t.send_status === "draft").length,
        pending: this.tasks.filter((t) => t.review_status === "pending").length,
        sent: this.tasks.filter((t) => t.send_status === "sent").length,
        failed: this.tasks.filter((t) => t.send_status === "failed").length,
        replied: this.tasks.filter((t) => t.reply_status === "replied").length
      };
    },

    currentSceneLabel() {
      return this.getSceneLabel(this.filters.scene);
    }
  },

  methods: {
    nowText() {
      const now = new Date();
      const yyyy = now.getFullYear();
      const mm = String(now.getMonth() + 1).padStart(2, "0");
      const dd = String(now.getDate()).padStart(2, "0");
      const hh = String(now.getHours()).padStart(2, "0");
      const mi = String(now.getMinutes()).padStart(2, "0");
      const ss = String(now.getSeconds()).padStart(2, "0");
      return `${yyyy}-${mm}-${dd} ${hh}:${mi}:${ss}`;
    },

    getSceneLabel(sceneKey) {
      const map = {
        first_touch: "首次触达",
        intent_followup: "意向客户触达",
        high_intent_followup: "高意向客户触达",
        salon_invite: "沙龙邀约"
      };
      return map[sceneKey] || sceneKey || "--";
    },

    getMailAccountLabel(mailAccountId) {
      const target = this.mailAccounts.find((item) => item.id === mailAccountId);
      if (!target) return "未选择";
      return `${target.account_name}（${target.email}）`;
    },

    getCurrentUserName() {
      try {
        const raw = localStorage.getItem("tradeos_session_v1");
        const parsed = raw ? JSON.parse(raw) : null;
        return parsed?.currentUser?.name || parsed?.currentUser?.username || parsed?.currentUser?.email || "我";
      } catch (error) {
        return "我";
      }
    },

    async fetchOwnerOptions() {
      try {
        const resp = await this.requestJson('/api/customers/owner-options');
        const owners = Array.isArray(resp?.data?.owners) ? resp.data.owners : [];
        this.ownerOptions = Array.from(new Set([this.getCurrentUserName(), ...owners]));
      } catch (error) {
        this.ownerOptions = [this.getCurrentUserName()];
      }
    },

    async requestJson(url, options = {}) {
      const resp = await fetch(url, {
        headers: {
          "Content-Type": "application/json",
          ...(options.headers || {})
        },
        ...options
      });

      const text = await resp.text();
      let data = null;

      try {
        data = text ? JSON.parse(text) : null;
      } catch {
        throw new Error(`接口返回不是合法 JSON：${url}`);
      }

      if (!resp.ok) {
        throw new Error(data?.detail || data?.message || `请求失败：${resp.status}`);
      }

      return data;
    },

    mapTaskItem(item) {
      return {
        id: item.id,
        customer_id: item.customer_id ?? null,
        company_name: item.company_name || "",
        contact_name: item.contact_name || "",
        email: item.email || "",
        scene_key: item.scene_key || "",
        mail_account_id: item.mail_account_id ?? null,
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
    },

    async fetchMailAccounts() {
      this.mailLoading = true;
      try {
        const data = await this.requestJson(`${this.apiBase}/mail-accounts/active`);
        this.mailAccounts = Array.isArray(data?.data) ? data.data : [];

        if (!this.batchCreateForm.mail_account_id && this.mailAccounts.length) {
          this.batchCreateForm.mail_account_id = this.mailAccounts[0].id;
        }

        if (!this.bulkMailAccountId && this.mailAccounts.length) {
          this.bulkMailAccountId = this.mailAccounts[0].id;
        }
      } catch (error) {
        console.error("加载发件箱失败：", error);
        this.mailAccounts = [];
        alert(error.message || "加载发件箱失败");
      } finally {
        this.mailLoading = false;
      }
    },

    async fetchTasks() {
      this.loading = true;
      this.errorMessage = "";

      try {
        const params = new URLSearchParams({
          page: String(this.page),
          page_size: String(this.pageSize),
          ...(this.filters.scene ? { scene_key: this.filters.scene } : {}),
          ...(this.filters.status && this.filters.status !== "all" ? { status: this.filters.status } : {}),
          ...(this.filters.date ? { date: this.filters.date } : {}),
          ...(this.filters.keyword ? { keyword: this.filters.keyword } : {}),
          ...(this.filters.openLevel !== "" ? { open_level: this.filters.openLevel } : {}),
          ...(this.filters.hasCalled !== "" ? { has_called: this.filters.hasCalled === "1" ? "true" : "false" } : {}),
          ...(this.filters.hasWechat !== "" ? { has_wechat_added: this.filters.hasWechat === "1" ? "true" : "false" } : {}),
          ...(this.filters.ownerScope === "mine" ? { owner_name: this.getCurrentUserName() } : {}),
          ...(this.filters.ownerScope === "unassigned" ? { unassigned_only: "true" } : {})
        });

        const data = await this.requestJson(`${this.apiBase}/outreach/tasks?${params.toString()}`);
        const items = Array.isArray(data?.data?.items) ? data.data.items : [];

        this.tasks = items.map((item) => this.mapTaskItem(item));
        this.total = Number(data?.data?.total || 0);

        const visibleIds = new Set(this.tasks.map((item) => item.id));
        this.selectedTaskIds = this.selectedTaskIds.filter((id) => visibleIds.has(id));

        if (this.activeTask && this.activeTask.id) {
          const latest = this.tasks.find((item) => item.id === this.activeTask.id);
          if (latest) {
            this.activeTask = { ...latest };
            if (!this.isEditMode) {
              this.editForm.subject = latest.subject || "";
              this.editForm.body = latest.body || "";
            }
          }
        }
      } catch (error) {
        console.error("加载任务列表失败：", error);
        this.errorMessage = error.message || "加载任务列表失败";
        this.tasks = [];
      } finally {
        this.loading = false;
      }
    },

    resetBatchCreateForm() {
      this.batchCreateForm = {
        scene_key: this.filters.scene || "first_touch",
        customer_source: "current_scene_customers",
        mail_account_id: this.mailAccounts.length ? this.mailAccounts[0].id : null,
        limit: 10,
        remark: "",
        force_regenerate: false
      };
    },

    updateTaskById(taskId, patch) {
      const index = this.tasks.findIndex((item) => item.id === taskId);
      if (index === -1) return null;

      const updated = {
        ...this.tasks[index],
        ...patch,
        updated_at: patch.updated_at || this.nowText()
      };

      this.tasks.splice(index, 1, updated);

      if (this.activeTask && this.activeTask.id === taskId) {
        this.activeTask = { ...updated };
        if (!this.isEditMode) {
          this.editForm.subject = updated.subject || "";
          this.editForm.body = updated.body || "";
        }
      }

      return updated;
    },

    openBatchCreateModal() {
      this.resetBatchCreateForm();
      this.batchCreateModalVisible = true;
      document.body.style.overflow = "hidden";
    },

    closeBatchCreateModal() {
      this.batchCreateModalVisible = false;
      this.resetBatchCreateForm();
      if (!this.drawerVisible) {
        document.body.style.overflow = "";
      }
    },

    async batchCreateTasks() {
      const limit = Number(this.batchCreateForm.limit || 0);

      if (!this.batchCreateForm.scene_key) {
        alert("请选择触达场景");
        return;
      }
      if (!this.batchCreateForm.customer_source) {
        alert("请选择客户来源");
        return;
      }
      if (!this.batchCreateForm.mail_account_id) {
        alert("请选择发送邮箱");
        return;
      }
      if (!limit || limit < 1) {
        alert("请输入正确的生成数量");
        return;
      }

      this.batchCreating = true;
      try {
        const resp = await this.requestJson(`${this.apiBase}/outreach/tasks/batch-generate`, {
          method: "POST",
          body: JSON.stringify({
            scene_key: this.batchCreateForm.scene_key,
            customer_source: this.batchCreateForm.customer_source,
            mail_account_id: this.batchCreateForm.mail_account_id,
            limit,
            force_regenerate: Boolean(this.batchCreateForm.force_regenerate),
            remark: this.batchCreateForm.remark || ""
          })
        });

        const result = resp?.data || {};
        await this.fetchTasks();
        this.filters.scene = this.batchCreateForm.scene_key;
        this.closeBatchCreateModal();

        alert(
          `批量生成完成：命中 ${result.total || 0} 个客户，新建 ${result.created || 0} 条，更新 ${result.updated || 0} 条，跳过 ${result.skipped || 0} 条，失败 ${result.failed || 0} 条`
        );
      } catch (error) {
        console.error("批量生成开发信失败：", error);
        alert(error.message || "批量生成开发信失败");
      } finally {
        this.batchCreating = false;
      }
    },

    toggleTask(id) {
      if (this.selectedTaskIds.includes(id)) {
        this.selectedTaskIds = this.selectedTaskIds.filter((item) => item !== id);
      } else {
        this.selectedTaskIds.push(id);
      }
    },

    toggleSelectAll() {
      if (this.isAllSelected) {
        const visibleIds = new Set(this.filteredTasks.map((item) => item.id));
        this.selectedTaskIds = this.selectedTaskIds.filter((id) => !visibleIds.has(id));
      } else {
        const merged = new Set([
          ...this.selectedTaskIds,
          ...this.filteredTasks.map((item) => item.id)
        ]);
        this.selectedTaskIds = Array.from(merged);
      }
    },

    async loadTaskEvents(taskId) {
      if (!taskId) {
        this.activeTaskEvents = [];
        return;
      }
      this.timelineLoading = true;
      try {
        const resp = await this.requestJson(`${this.apiBase}/outreach/tasks/${taskId}/events`);
        const data = resp?.data || {};
        const emailEvents = Array.isArray(data.email_events) ? data.email_events : [];
        const interactionEvents = Array.isArray(data.interaction_events) ? data.interaction_events : [];
        this.activeTaskEvents = [
          ...emailEvents.map((item) => ({
            type: item.event_type || 'event',
            time: item.event_time || '',
            title: item.event_type === 'opened' ? '邮件被打开' : item.event_type === 'generated' ? '任务已生成' : item.event_type,
            desc: item.event_source || ''
          })),
          ...interactionEvents.map((item) => ({
            type: item.interaction_type || 'interaction',
            time: item.created_at || '',
            title: item.interaction_type === 'phone_called' ? '已电话' : item.interaction_type === 'wechat_added' ? '已加微信' : item.interaction_type,
            desc: item.remark || ''
          }))
        ].sort((a, b) => new Date(b.time || 0) - new Date(a.time || 0));
      } catch (error) {
        console.error('加载任务事件失败：', error);
        this.activeTaskEvents = [];
      } finally {
        this.timelineLoading = false;
      }
    },

    async applyOwnerToActiveTask() {
      if (!this.activeTask?.customer_id) return;
      await this.requestJson("/api/customers/assign-owner", {
        method: "POST",
        body: JSON.stringify({
          customer_ids: [this.activeTask.customer_id],
          owner_name: this.ownerDraft || null,
          assigned_by: this.getCurrentUserName(),
          sync_tasks: true
        })
      });
      this.tasks = this.tasks.map((item) => item.customer_id === this.activeTask.customer_id ? { ...item, owner_name: this.ownerDraft || '' } : item);
      this.activeTask = { ...this.activeTask, owner_name: this.ownerDraft || '' };
      await this.fetchOwnerOptions();
      alert(`负责人已更新为：${this.ownerDraft || '待分配'}`);
    },

    async openDrawer(task) {
      this.activeTask = { ...task };
      this.ownerDraft = task.owner_name || '';
      this.isEditMode = false;
      this.editForm.subject = task.subject || "";
      this.editForm.body = task.body || "";
      this.drawerVisible = true;
      document.body.style.overflow = "hidden";
      await this.loadTaskEvents(task.id);
    },

    closeDrawer() {
      this.drawerVisible = false;
      this.activeTask = {};
      this.activeTaskEvents = [];
      this.ownerDraft = "";
      this.isEditMode = false;
      this.editForm.subject = "";
      this.editForm.body = "";
      if (!this.batchCreateModalVisible) {
        document.body.style.overflow = "";
      }
    },

    startEditTask() {
      if (!this.activeTask || !this.activeTask.id) return;
      this.isEditMode = true;
      this.editForm.subject = this.activeTask.subject || "";
      this.editForm.body = this.activeTask.body || "";
    },

    cancelEditTask() {
      this.isEditMode = false;
      this.editForm.subject = this.activeTask.subject || "";
      this.editForm.body = this.activeTask.body || "";
    },

    async saveTaskContent() {
      if (!this.activeTask || !this.activeTask.id) return;

      const subject = this.editForm.subject.trim();
      const body = this.editForm.body.trim();

      this.saving = true;
      try {
        const resp = await this.requestJson(`${this.apiBase}/outreach/tasks/${this.activeTask.id}`, {
          method: "PUT",
          body: JSON.stringify({
            subject,
            body
          })
        });

        const updated = this.mapTaskItem(resp.data);
        this.updateTaskById(updated.id, updated);
        this.isEditMode = false;
      } catch (error) {
        console.error("保存任务内容失败：", error);
        alert(error.message || "保存任务内容失败");
      } finally {
        this.saving = false;
      }
    },

    async updateActiveTaskMailAccount() {
      if (!this.activeTask || !this.activeTask.id) return;

      this.saving = true;
      try {
        const resp = await this.requestJson(`${this.apiBase}/outreach/tasks/${this.activeTask.id}`, {
          method: "PUT",
          body: JSON.stringify({
            mail_account_id: this.activeTask.mail_account_id || null
          })
        });

        const updated = this.mapTaskItem(resp.data);
        this.updateTaskById(updated.id, updated);
      } catch (error) {
        console.error("更新发送邮箱失败：", error);
        alert(error.message || "更新发送邮箱失败");
      } finally {
        this.saving = false;
      }
    },

    async approveTask(task) {
      if (!task || !task.id) return;

      try {
        const resp = await this.requestJson(`${this.apiBase}/outreach/tasks/${task.id}`, {
          method: "PUT",
          body: JSON.stringify({
            review_status: "approved"
          })
        });

        const updated = this.mapTaskItem(resp.data);
        this.updateTaskById(updated.id, updated);
      } catch (error) {
        console.error("审核任务失败：", error);
        alert(error.message || "审核任务失败");
      }
    },

    async sendTask(task) {
      if (!task || !task.id) return;

      const current = this.tasks.find((item) => item.id === task.id) || task;
      if (!current.mail_account_id) {
        alert("请先选择发送邮箱");
        return;
      }
      if (this.sendingTaskIds.includes(task.id)) {
        return;
      }

      this.sendingTaskIds.push(task.id);
      try {
        const resp = await this.requestJson(`${this.apiBase}/outreach/tasks/${task.id}/send`, {
          method: "POST"
        });

        const updated = this.mapTaskItem(resp.data);
        this.updateTaskById(updated.id, updated);
        alert("任务发送成功");
      } catch (error) {
        console.error("发送任务失败：", error);
        alert(error.message || "发送任务失败");
      } finally {
        this.sendingTaskIds = this.sendingTaskIds.filter((id) => id !== task.id);
      }
    },

    async deleteTask(taskId) {
      if (!taskId) return;

      const ok = window.confirm("确认删除这条开发信任务吗？");
      if (!ok) return;

      try {
        await this.requestJson(`${this.apiBase}/outreach/tasks/${taskId}`, {
          method: "DELETE"
        });

        this.tasks = this.tasks.filter((item) => item.id !== taskId);
        this.selectedTaskIds = this.selectedTaskIds.filter((id) => id !== taskId);

        if (this.activeTask && this.activeTask.id === taskId) {
          this.closeDrawer();
        }

        alert("任务已删除");
      } catch (error) {
        console.error("删除任务失败：", error);
        alert(error.message || "删除任务失败");
      }
    },

    async batchApplyMailAccount() {
      if (!this.selectedTaskIds.length) {
        alert("请先勾选任务");
        return;
      }

      if (!this.bulkMailAccountId) {
        alert("请选择批量发件箱");
        return;
      }

      this.batchAssigning = true;
      try {
        const resp = await this.requestJson(`${this.apiBase}/outreach/tasks/batch-assign-mail-account`, {
          method: "POST",
          body: JSON.stringify({
            task_ids: this.selectedTaskIds,
            mail_account_id: this.bulkMailAccountId
          })
        });

        await this.fetchTasks();

        const updatedCount = Number(resp?.data?.updated_count || this.selectedTaskIds.length || 0);
        alert(`批量应用邮箱成功，已更新 ${updatedCount} 条任务`);
      } catch (error) {
        console.error("批量应用邮箱失败：", error);
        alert(error.message || "批量应用邮箱失败");
      } finally {
        this.batchAssigning = false;
      }
    },

    async batchApprove() {
      if (!this.selectedTaskIds.length) return;

      let successCount = 0;
      let failCount = 0;

      for (const taskId of this.selectedTaskIds) {
        try {
          const resp = await this.requestJson(`${this.apiBase}/outreach/tasks/${taskId}`, {
            method: "PUT",
            body: JSON.stringify({
              review_status: "approved"
            })
          });
          const updated = this.mapTaskItem(resp.data);
          this.updateTaskById(updated.id, updated);
          successCount += 1;
        } catch (error) {
          failCount += 1;
          console.error(`批量审核失败 task_id=${taskId}:`, error);
        }
      }

      alert(`批量审核完成：成功 ${successCount} 条，失败 ${failCount} 条`);
    },

    async batchSend() {
      if (!this.selectedTaskIds.length) return;

      const invalidTasks = this.tasks.filter(
        (task) => this.selectedTaskIds.includes(task.id) && !task.mail_account_id
      );
      if (invalidTasks.length) {
        alert("存在未选择发送邮箱的任务，请先补齐发件箱");
        return;
      }

      this.batchSending = true;
      let successCount = 0;
      let failCount = 0;

      try {
        for (const taskId of this.selectedTaskIds) {
          try {
            const resp = await this.requestJson(`${this.apiBase}/outreach/tasks/${taskId}/send`, {
              method: "POST"
            });
            const updated = this.mapTaskItem(resp.data);
            this.updateTaskById(updated.id, updated);
            successCount += 1;
          } catch (error) {
            failCount += 1;
            console.error(`批量发送失败 task_id=${taskId}:`, error);
          }
        }

        alert(`批量发送完成：成功 ${successCount} 条，失败 ${failCount} 条`);
      } finally {
        this.batchSending = false;
      }
    },

    async batchDelete() {
      if (!this.selectedTaskIds.length) return;

      const ok = window.confirm(`确认删除选中的 ${this.selectedTaskIds.length} 条任务吗？`);
      if (!ok) return;

      try {
        const resp = await this.requestJson(`${this.apiBase}/outreach/tasks/batch-delete`, {
          method: "POST",
          body: JSON.stringify({
            task_ids: this.selectedTaskIds
          })
        });

        const deletedIds = Array.isArray(resp?.data?.deleted_task_ids)
          ? resp.data.deleted_task_ids
          : [];
        const deletedSet = new Set(deletedIds);

        this.tasks = this.tasks.filter((task) => !deletedSet.has(task.id));
        this.selectedTaskIds = [];

        if (this.activeTask && this.activeTask.id && deletedSet.has(this.activeTask.id)) {
          this.closeDrawer();
        }

        alert(`已删除 ${resp?.data?.deleted_count || deletedIds.length || 0} 条任务`);
      } catch (error) {
        console.error("批量删除任务失败：", error);
        alert(error.message || "批量删除任务失败");
      }
    }
  },

  async mounted() {
    await Promise.all([
      this.fetchMailAccounts(),
      this.fetchOwnerOptions(),
      this.fetchTasks()
    ]);
  },

  beforeUnmount() {
    document.body.style.overflow = "";
  }
}).mount("#taskCenterApp");