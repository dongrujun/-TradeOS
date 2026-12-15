/**
 * 数据看板（原生 JS，无 Vue）
 * APIs: /api/dashboard/overview | province-detail | funnel-detail
 */
(function () {
  "use strict";

  var API_BASE = "/api";
  var D = window.HxDom;

  var state = {
    loading: false,
    errorMessage: "",
    kpis: {
      total_customers: 0,
      has_email_customers: 0,
      new_customers_today: 0,
      total_tasks: 0,
      draft_tasks: 0,
      total_sent: 0,
      today_sent: 0,
      total_opened: 0,
      total_replied: 0,
      open_rate: 0,
      reply_rate: 0
    },
    industryData: [],
    provinceData: [],
    trend7d: [],
    funnel: {
      pool: 0,
      sent: 0,
      opened: 0,
      replied: 0
    },
    provinceDetailVisible: false,
    provinceDetailLoading: false,
    currentProvince: "",
    provinceCityData: [],
    funnelDetailVisible: false,
    funnelDetailLoading: false,
    funnelDetailStage: "opened",
    funnelDateFrom: "",
    funnelDateTo: "",
    funnelPage: 1,
    funnelPageSize: 20,
    funnelTotal: 0,
    funnelTotalPages: 0,
    funnelRows: []
  };

  var charts = {
    trend: null,
    industry: null,
    province: null,
    funnel: null,
    provinceDetail: null
  };

  var el = {};

  function $(id) {
    return document.getElementById(id);
  }

  function formatNumber(value) {
    return D && D.formatNumber
      ? D.formatNumber(value)
      : Number(value || 0).toLocaleString("zh-CN");
  }

  function formatPercent(value) {
    return Number(value || 0).toFixed(2) + "%";
  }

  function formatDateTime(value) {
    if (D && D.fmtDate) return D.fmtDate(value, 16);
    if (!value) return "-";
    return String(value).replace("T", " ").slice(0, 16);
  }

  function escapeHtml(value) {
    return D && D.escapeHtml
      ? D.escapeHtml(value)
      : String(value == null ? "" : value)
          .replace(/&/g, "&amp;")
          .replace(/</g, "&lt;")
          .replace(/>/g, "&gt;")
          .replace(/"/g, "&quot;")
          .replace(/'/g, "&#39;");
  }

  function getFunnelStageLabel(stage) {
    var map = {
      pool: "可触达客户名单",
      sent: "已发送客户名单",
      opened: "已打开客户名单",
      replied: "已回复客户名单"
    };
    return map[stage] || "漏斗客户明细";
  }

  function cacheEls() {
    el.loading = $("dashboardLoading");
    el.error = $("dashboardError");
    el.errorMsg = $("dashboardErrorMsg");
    el.main = $("dashboardMain");
    el.retry = $("btnRetryOverview");

    el.kpiTotalCustomers = $("kpiTotalCustomers");
    el.kpiHasEmail = $("kpiHasEmail");
    el.kpiNewToday = $("kpiNewToday");
    el.kpiTotalTasks = $("kpiTotalTasks");
    el.kpiDraftTasks = $("kpiDraftTasks");
    el.kpiTotalSent = $("kpiTotalSent");
    el.kpiTodaySent = $("kpiTodaySent");
    el.kpiTotalOpened = $("kpiTotalOpened");
    el.kpiOpenRate = $("kpiOpenRate");
    el.kpiTotalReplied = $("kpiTotalReplied");
    el.kpiReplyRate = $("kpiReplyRate");

    el.funnelPool = $("funnelPool");
    el.funnelSent = $("funnelSent");
    el.funnelOpened = $("funnelOpened");
    el.funnelReplied = $("funnelReplied");

    el.provinceBackdrop = $("provinceDetailBackdrop");
    el.provincePanel = $("provinceDetailPanel");
    el.provinceTitle = $("provinceDetailTitle");
    el.provinceLoading = $("provinceDetailLoading");
    el.provinceEmpty = $("provinceDetailEmpty");
    el.provinceChart = $("provinceDetailChart");
    el.btnCloseProvince = $("btnCloseProvinceDetail");

    el.funnelBackdrop = $("funnelDetailBackdrop");
    el.funnelPanel = $("funnelDetailPanel");
    el.funnelTitle = $("funnelDetailTitle");
    el.funnelLoading = $("funnelDetailLoading");
    el.funnelEmpty = $("funnelDetailEmpty");
    el.funnelContent = $("funnelDetailContent");
    el.funnelTotalLabel = $("funnelTotalLabel");
    el.funnelPageLabel = $("funnelPageLabel");
    el.funnelList = $("funnelCustomerList");
    el.funnelDateFrom = $("funnelDateFrom");
    el.funnelDateTo = $("funnelDateTo");
    el.btnFunnelFilter = $("btnFunnelFilter");
    el.btnFunnelFilterAll = $("btnFunnelFilterAll");
    el.btnFunnelPrev = $("btnFunnelPrev");
    el.btnFunnelNext = $("btnFunnelNext");
    el.btnCloseFunnel = $("btnCloseFunnelDetail");
  }

  async function requestJson(url, options) {
    options = options || {};
    var response = await fetch(url, {
      headers: Object.assign(
        { "Content-Type": "application/json" },
        options.headers || {}
      ),
      method: options.method,
      body: options.body
    });

    var text = await response.text();
    var data = null;
    try {
      data = text ? JSON.parse(text) : null;
    } catch (error) {
      throw new Error("接口返回不是合法 JSON：" + url);
    }

    if (!response.ok) {
      throw new Error(
        (data && (data.detail || data.message)) ||
          ("请求失败：" + response.status)
      );
    }
    return data;
  }

  function safeDisposeChart(key) {
    if (charts[key]) {
      charts[key].dispose();
      charts[key] = null;
    }
  }

  function setViewMode(mode) {
    if (el.loading) el.loading.hidden = mode !== "loading";
    if (el.error) el.error.hidden = mode !== "error";
    if (el.main) el.main.hidden = mode !== "main";
  }

  function renderKpis() {
    var k = state.kpis;
    if (el.kpiTotalCustomers) el.kpiTotalCustomers.textContent = formatNumber(k.total_customers);
    if (el.kpiHasEmail) el.kpiHasEmail.textContent = formatNumber(k.has_email_customers);
    if (el.kpiNewToday) el.kpiNewToday.textContent = "今日新增 " + formatNumber(k.new_customers_today);
    if (el.kpiTotalTasks) el.kpiTotalTasks.textContent = formatNumber(k.total_tasks);
    if (el.kpiDraftTasks) el.kpiDraftTasks.textContent = "草稿 " + formatNumber(k.draft_tasks);
    if (el.kpiTotalSent) el.kpiTotalSent.textContent = formatNumber(k.total_sent);
    if (el.kpiTodaySent) el.kpiTodaySent.textContent = "今日发送 " + formatNumber(k.today_sent);
    if (el.kpiTotalOpened) el.kpiTotalOpened.textContent = formatNumber(k.total_opened);
    if (el.kpiOpenRate) el.kpiOpenRate.textContent = "打开率 " + formatPercent(k.open_rate);
    if (el.kpiTotalReplied) el.kpiTotalReplied.textContent = formatNumber(k.total_replied);
    if (el.kpiReplyRate) el.kpiReplyRate.textContent = "回复率 " + formatPercent(k.reply_rate);

    if (el.funnelPool) el.funnelPool.textContent = formatNumber(state.funnel.pool);
    if (el.funnelSent) el.funnelSent.textContent = formatNumber(state.funnel.sent);
    if (el.funnelOpened) el.funnelOpened.textContent = formatNumber(state.funnel.opened);
    if (el.funnelReplied) el.funnelReplied.textContent = formatNumber(state.funnel.replied);
  }

  function initTrendChart() {
    var chartDom = $("trendChart");
    if (!chartDom || typeof echarts === "undefined") return;

    safeDisposeChart("trend");
    charts.trend = echarts.init(chartDom);

    var xData = state.trend7d.map(function (item) {
      return (item.date || "").slice(5);
    });
    var yData = state.trend7d.map(function (item) {
      return Number(item.value || 0);
    });

    charts.trend.setOption({
      color: ["#f1652f", "#1b1b18", "#7e8f76", "#d0a05b", "#6f7ea8", "#b46f6f"],
      tooltip: { trigger: "axis" },
      grid: { left: 40, right: 20, top: 30, bottom: 40 },
      xAxis: {
        type: "category",
        data: xData,
        axisLine: { lineStyle: { color: "#d7d6ce" } },
        axisLabel: { color: "#4d4d47" }
      },
      yAxis: {
        type: "value",
        minInterval: 1,
        axisLine: { show: false },
        splitLine: { lineStyle: { color: "#e6e5df" } },
        axisLabel: { color: "#787870" }
      },
      series: [
        {
          name: "发送量",
          type: "line",
          smooth: true,
          data: yData,
          symbolSize: 7,
          lineStyle: { color: "#f1652f", width: 3 },
          itemStyle: { color: "#f1652f" },
          areaStyle: { color: "rgba(241,101,47,.10)" }
        }
      ]
    });
  }

  function initIndustryChart() {
    var chartDom = $("industryChart");
    if (!chartDom || typeof echarts === "undefined") return;

    safeDisposeChart("industry");
    charts.industry = echarts.init(chartDom);

    var chartData = state.industryData.length
      ? state.industryData
      : [{ name: "暂无数据", value: 0 }];

    charts.industry.setOption({
      color: ["#f1652f", "#1b1b18", "#7e8f76", "#d0a05b", "#6f7ea8", "#b46f6f"],
      tooltip: { trigger: "item" },
      legend: {
        bottom: 0,
        textStyle: { color: "#4d4d47" }
      },
      series: [
        {
          name: "行业分布",
          type: "pie",
          radius: ["42%", "70%"],
          center: ["50%", "45%"],
          avoidLabelOverlap: true,
          label: { show: true, formatter: "{b}\n{d}%" },
          data: chartData
        }
      ]
    });
  }

  function initProvinceChart() {
    var chartDom = $("provinceChart");
    if (!chartDom || typeof echarts === "undefined") return;

    safeDisposeChart("province");
    charts.province = echarts.init(chartDom);

    var yData = state.provinceData.length
      ? state.provinceData.map(function (item) { return item.name; })
      : ["暂无数据"];
    var xData = state.provinceData.length
      ? state.provinceData.map(function (item) { return Number(item.value || 0); })
      : [0];

    charts.province.setOption({
      color: ["#f1652f", "#1b1b18", "#7e8f76", "#d0a05b", "#6f7ea8", "#b46f6f"],
      tooltip: { trigger: "axis" },
      grid: { left: 90, right: 20, top: 20, bottom: 20 },
      xAxis: {
        type: "value",
        minInterval: 1,
        axisLine: { show: false },
        splitLine: { lineStyle: { color: "#e6e5df" } },
        axisLabel: { color: "#787870" }
      },
      yAxis: {
        type: "category",
        data: yData,
        axisLine: { lineStyle: { color: "#d7d6ce" } },
        axisLabel: { color: "#4d4d47" }
      },
      series: [
        {
          name: "省份分布",
          type: "bar",
          data: xData,
          barWidth: 18,
          itemStyle: {
            color: "#f1652f",
            borderRadius: [0, 8, 8, 0]
          }
        }
      ]
    });

    charts.province.off("click");
    charts.province.on("click", function (params) {
      if (params && params.name) openProvinceDetail(params.name);
    });
  }

  function initFunnelChart() {
    var chartDom = $("funnelChart");
    if (!chartDom || typeof echarts === "undefined") return;

    safeDisposeChart("funnel");
    charts.funnel = echarts.init(chartDom);

    var funnelMax = Math.max(
      Number(state.funnel.pool || 0),
      Number(state.funnel.sent || 0),
      Number(state.funnel.opened || 0),
      Number(state.funnel.replied || 0),
      1
    );

    charts.funnel.setOption({
      color: ["#f1652f", "#1b1b18", "#7e8f76", "#d0a05b", "#6f7ea8", "#b46f6f"],
      tooltip: {
        trigger: "item",
        formatter: "{b}: {c}<br/>点击查看客户明细"
      },
      series: [
        {
          name: "客户转化",
          type: "funnel",
          left: "10%",
          top: 20,
          bottom: 20,
          width: "80%",
          min: 0,
          max: funnelMax,
          minSize: "20%",
          maxSize: "100%",
          sort: "descending",
          gap: 4,
          label: {
            show: true,
            position: "inside",
            formatter: "{b}\n{c}"
          },
          data: [
            { value: Number(state.funnel.pool || 0), name: "可触达客户" },
            { value: Number(state.funnel.sent || 0), name: "已发送客户" },
            { value: Number(state.funnel.opened || 0), name: "已打开客户" },
            { value: Number(state.funnel.replied || 0), name: "已回复客户" }
          ]
        }
      ]
    });

    charts.funnel.off("click");
    charts.funnel.on("click", function (params) {
      var name = (params && params.name) || "";
      var map = {
        "可触达客户": "pool",
        "已发送客户": "sent",
        "已打开客户": "opened",
        "已回复客户": "replied"
      };
      if (map[name]) openFunnelDetail(map[name]);
    });
  }

  function initAllCharts() {
    initTrendChart();
    initIndustryChart();
    initProvinceChart();
    initFunnelChart();
  }

  async function fetchOverview() {
    state.loading = true;
    state.errorMessage = "";
    setViewMode("loading");

    try {
      var resp = await requestJson(API_BASE + "/dashboard/overview");
      var data = (resp && resp.data) || {};

      state.kpis = Object.assign({}, state.kpis, data.kpis || {});
      state.industryData = Array.isArray(data.industry_distribution)
        ? data.industry_distribution
        : [];
      state.provinceData = Array.isArray(data.province_distribution)
        ? data.province_distribution
        : [];
      state.trend7d = Array.isArray(data.trend_7d) ? data.trend_7d : [];
      state.funnel = Object.assign({}, state.funnel, data.funnel || {});

      state.loading = false;
      setViewMode("main");
      renderKpis();

      requestAnimationFrame(function () {
        initAllCharts();
      });
    } catch (error) {
      console.error("加载仪表盘失败：", error);
      state.errorMessage = error.message || "加载仪表盘失败";
      state.loading = false;
      if (el.errorMsg) el.errorMsg.textContent = state.errorMessage;
      setViewMode("error");
    }
  }

  function renderProvinceDetailBody() {
    if (el.provinceLoading) el.provinceLoading.hidden = !state.provinceDetailLoading;
    if (state.provinceDetailLoading) {
      if (el.provinceEmpty) el.provinceEmpty.hidden = true;
      if (el.provinceChart) el.provinceChart.hidden = true;
      return;
    }

    var hasData = state.provinceCityData.length > 0;
    if (el.provinceEmpty) el.provinceEmpty.hidden = hasData;
    if (el.provinceChart) el.provinceChart.hidden = !hasData;
  }

  function initProvinceDetailChart() {
    var chartDom = el.provinceChart || $("provinceDetailChart");
    if (!chartDom || typeof echarts === "undefined") return;

    safeDisposeChart("provinceDetail");
    charts.provinceDetail = echarts.init(chartDom);

    var yData = state.provinceCityData.length
      ? state.provinceCityData.map(function (item) { return item.name; })
      : ["暂无数据"];
    var xData = state.provinceCityData.length
      ? state.provinceCityData.map(function (item) { return Number(item.value || 0); })
      : [0];

    charts.provinceDetail.setOption({
      color: ["#f1652f", "#1b1b18", "#7e8f76", "#d0a05b", "#6f7ea8", "#b46f6f"],
      tooltip: { trigger: "axis" },
      grid: { left: 90, right: 20, top: 20, bottom: 20 },
      xAxis: {
        type: "value",
        minInterval: 1,
        axisLine: { show: false },
        splitLine: { lineStyle: { color: "#e6e5df" } },
        axisLabel: { color: "#787870" }
      },
      yAxis: {
        type: "category",
        data: yData,
        axisLine: { lineStyle: { color: "#d7d6ce" } },
        axisLabel: { color: "#4d4d47" }
      },
      series: [
        {
          name: "城市分布",
          type: "bar",
          data: xData,
          barWidth: 16,
          itemStyle: {
            color: "#f1652f",
            borderRadius: [0, 8, 8, 0]
          }
        }
      ]
    });
  }

  async function openProvinceDetail(province) {
    state.currentProvince = province;
    state.provinceDetailVisible = true;
    state.provinceDetailLoading = true;
    state.provinceCityData = [];
    document.body.style.overflow = "hidden";

    if (el.provinceBackdrop) el.provinceBackdrop.hidden = false;
    if (el.provincePanel) el.provincePanel.classList.add("is-open");
    if (el.provinceTitle) el.provinceTitle.textContent = province || "地区明细";
    renderProvinceDetailBody();

    try {
      var resp = await requestJson(
        API_BASE +
          "/dashboard/province-detail?province=" +
          encodeURIComponent(province)
      );
      state.provinceCityData = Array.isArray(resp && resp.data && resp.data.city_distribution)
        ? resp.data.city_distribution
        : [];
      state.provinceDetailLoading = false;
      renderProvinceDetailBody();

      if (state.provinceCityData.length) {
        requestAnimationFrame(function () {
          initProvinceDetailChart();
        });
      }
    } catch (error) {
      console.error("加载省份城市明细失败：", error);
      state.provinceDetailLoading = false;
      renderProvinceDetailBody();
      alert(error.message || "加载省份城市明细失败");
    }
  }

  function closeProvinceDetail() {
    state.provinceDetailVisible = false;
    state.provinceDetailLoading = false;
    state.currentProvince = "";
    state.provinceCityData = [];
    safeDisposeChart("provinceDetail");
    document.body.style.overflow = "";
    if (el.provinceBackdrop) el.provinceBackdrop.hidden = true;
    if (el.provincePanel) el.provincePanel.classList.remove("is-open");
    if (el.provinceTitle) el.provinceTitle.textContent = "地区明细";
    if (el.provinceLoading) el.provinceLoading.hidden = true;
    if (el.provinceEmpty) el.provinceEmpty.hidden = true;
    if (el.provinceChart) el.provinceChart.hidden = true;
  }

  function renderFunnelDetailBody() {
    if (el.funnelLoading) el.funnelLoading.hidden = !state.funnelDetailLoading;

    if (state.funnelDetailLoading) {
      if (el.funnelEmpty) el.funnelEmpty.hidden = true;
      if (el.funnelContent) el.funnelContent.hidden = true;
      return;
    }

    var hasRows = state.funnelRows.length > 0;
    if (el.funnelEmpty) el.funnelEmpty.hidden = hasRows;
    if (el.funnelContent) el.funnelContent.hidden = !hasRows;
    if (!hasRows) return;

    if (el.funnelTotalLabel) {
      el.funnelTotalLabel.textContent = "共 " + formatNumber(state.funnelTotal) + " 个客户";
    }
    if (el.funnelPageLabel) {
      el.funnelPageLabel.textContent =
        "第 " + state.funnelPage + " / " + (state.funnelTotalPages || 1) + " 页";
    }

    if (el.btnFunnelPrev) el.btnFunnelPrev.disabled = state.funnelPage <= 1;
    if (el.btnFunnelNext) {
      el.btnFunnelNext.disabled =
        !state.funnelTotalPages || state.funnelPage >= state.funnelTotalPages;
    }

    if (!el.funnelList) return;
    el.funnelList.innerHTML = state.funnelRows
      .map(function (row) {
        var website = row.website
          ? '<a href="' +
            escapeHtml(row.website) +
            '" target="_blank" rel="noopener">打开官网</a>'
          : "";
        var subject = row.latest_subject
          ? "<span>最近主题：" + escapeHtml(row.latest_subject) + "</span>"
          : "";
        return (
          '<article class="dashboard-customer-card">' +
          '<div class="dashboard-customer-card__main">' +
          "<div>" +
          '<h4 class="dashboard-customer-card__title">' +
          escapeHtml(row.company_name || "未命名客户") +
          "</h4>" +
          '<p class="dashboard-customer-card__meta">' +
          escapeHtml(row.country || "未知国家") +
          " / " +
          escapeHtml(row.province || "未知地区") +
          " / " +
          escapeHtml(row.city_name || "未知城市") +
          " · " +
          escapeHtml(row.industry || "未分类行业") +
          "</p>" +
          "</div>" +
          '<div class="dashboard-customer-card__score">Score ' +
          escapeHtml(row.score || 0) +
          "</div>" +
          "</div>" +
          '<div class="dashboard-customer-card__grid">' +
          "<div><span>邮箱</span><strong>" +
          escapeHtml(row.email || "-") +
          "</strong></div>" +
          "<div><span>电话</span><strong>" +
          escapeHtml(row.phone || "-") +
          "</strong></div>" +
          "<div><span>打开次数</span><strong>" +
          escapeHtml(formatNumber(row.total_open_count)) +
          "</strong></div>" +
          "<div><span>最近打开</span><strong>" +
          escapeHtml(formatDateTime(row.last_opened_at)) +
          "</strong></div>" +
          "<div><span>最近发送</span><strong>" +
          escapeHtml(formatDateTime(row.latest_sent_at)) +
          "</strong></div>" +
          "<div><span>回复状态</span><strong>" +
          escapeHtml(row.reply_status || "none") +
          "</strong></div>" +
          "</div>" +
          '<div class="dashboard-customer-card__footer">' +
          website +
          subject +
          "</div>" +
          "</article>"
        );
      })
      .join("");
  }

  async function openFunnelDetail(stage) {
    state.funnelDetailStage = stage || "opened";
    state.funnelDetailVisible = true;
    state.funnelRows = [];
    state.funnelTotal = 0;
    state.funnelTotalPages = 0;
    document.body.style.overflow = "hidden";

    if (el.funnelBackdrop) el.funnelBackdrop.hidden = false;
    if (el.funnelPanel) el.funnelPanel.classList.add("is-open");
    if (el.funnelTitle) {
      el.funnelTitle.textContent = getFunnelStageLabel(state.funnelDetailStage);
    }

    await fetchFunnelDetail(1);
  }

  function closeFunnelDetail() {
    state.funnelDetailVisible = false;
    state.funnelDetailLoading = false;
    state.funnelRows = [];
    state.funnelTotal = 0;
    state.funnelTotalPages = 0;
    document.body.style.overflow = "";
    if (el.funnelBackdrop) el.funnelBackdrop.hidden = true;
    if (el.funnelPanel) el.funnelPanel.classList.remove("is-open");
    if (el.funnelLoading) el.funnelLoading.hidden = true;
    if (el.funnelEmpty) el.funnelEmpty.hidden = true;
    if (el.funnelContent) el.funnelContent.hidden = true;
    if (el.funnelList) el.funnelList.innerHTML = "";
  }

  function clearFunnelDateFilter() {
    state.funnelDateFrom = "";
    state.funnelDateTo = "";
    if (el.funnelDateFrom) el.funnelDateFrom.value = "";
    if (el.funnelDateTo) el.funnelDateTo.value = "";
    fetchFunnelDetail(1);
  }

  async function fetchFunnelDetail(page) {
    state.funnelDetailLoading = true;
    state.funnelPage = page || 1;
    renderFunnelDetailBody();

    state.funnelDateFrom = (el.funnelDateFrom && el.funnelDateFrom.value) || "";
    state.funnelDateTo = (el.funnelDateTo && el.funnelDateTo.value) || "";

    var params = new URLSearchParams();
    params.set("stage", state.funnelDetailStage || "opened");
    params.set("page", String(state.funnelPage));
    params.set("page_size", String(state.funnelPageSize));
    if (state.funnelDateFrom) params.set("date_from", state.funnelDateFrom);
    if (state.funnelDateTo) params.set("date_to", state.funnelDateTo);

    try {
      var resp = await requestJson(
        API_BASE + "/dashboard/funnel-detail?" + params.toString()
      );
      var data = (resp && resp.data) || {};
      state.funnelRows = Array.isArray(data.items) ? data.items : [];
      state.funnelTotal = Number(data.total || 0);
      state.funnelTotalPages = Number(data.total_pages || 0);
      state.funnelPage = Number(data.page || page);
    } catch (error) {
      console.error("加载漏斗客户明细失败：", error);
      alert(error.message || "加载漏斗客户明细失败");
    } finally {
      state.funnelDetailLoading = false;
      renderFunnelDetailBody();
    }
  }

  function handleResize() {
    if (charts.trend) charts.trend.resize();
    if (charts.industry) charts.industry.resize();
    if (charts.province) charts.province.resize();
    if (charts.funnel) charts.funnel.resize();
    if (charts.provinceDetail) charts.provinceDetail.resize();
  }

  function bindEvents() {
    if (el.retry) {
      el.retry.addEventListener("click", function () {
        fetchOverview();
      });
    }

    document.querySelectorAll("[data-funnel-stage]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        openFunnelDetail(btn.getAttribute("data-funnel-stage"));
      });
    });

    if (el.btnCloseProvince) {
      el.btnCloseProvince.addEventListener("click", closeProvinceDetail);
    }
    if (el.provinceBackdrop) {
      el.provinceBackdrop.addEventListener("click", closeProvinceDetail);
    }

    if (el.btnCloseFunnel) {
      el.btnCloseFunnel.addEventListener("click", closeFunnelDetail);
    }
    if (el.funnelBackdrop) {
      el.funnelBackdrop.addEventListener("click", closeFunnelDetail);
    }
    if (el.btnFunnelFilter) {
      el.btnFunnelFilter.addEventListener("click", function () {
        fetchFunnelDetail(1);
      });
    }
    if (el.btnFunnelFilterAll) {
      el.btnFunnelFilterAll.addEventListener("click", clearFunnelDateFilter);
    }
    if (el.btnFunnelPrev) {
      el.btnFunnelPrev.addEventListener("click", function () {
        if (state.funnelPage > 1) fetchFunnelDetail(state.funnelPage - 1);
      });
    }
    if (el.btnFunnelNext) {
      el.btnFunnelNext.addEventListener("click", function () {
        if (state.funnelPage < state.funnelTotalPages) {
          fetchFunnelDetail(state.funnelPage + 1);
        }
      });
    }

    window.addEventListener("resize", handleResize);
    window.addEventListener("beforeunload", function () {
      window.removeEventListener("resize", handleResize);
      safeDisposeChart("trend");
      safeDisposeChart("industry");
      safeDisposeChart("province");
      safeDisposeChart("funnel");
      safeDisposeChart("provinceDetail");
      document.body.style.overflow = "";
    });
  }

  function init() {
    if (window.HxSession && !HxSession.isLoggedIn()) {
      location.replace(
        "./login.html?next=" + encodeURIComponent("./dashboard.html")
      );
      return;
    }

    cacheEls();
    bindEvents();
    fetchOverview();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
