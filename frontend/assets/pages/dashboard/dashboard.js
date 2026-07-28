const { createApp, nextTick } = Vue;

createApp({
  data() {
    return {
      apiBase: "/api",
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
      funnelRows: [],

      charts: {
        trend: null,
        industry: null,
        province: null,
        funnel: null,
        provinceDetail: null
      }
    };
  },

  methods: {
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
        throw new Error(data?.detail || data?.message || `请求失败：${response.status}`);
      }

      return data;
    },

    formatNumber(value) {
      return Number(value || 0).toLocaleString("zh-CN");
    },

    formatPercent(value) {
      return `${Number(value || 0).toFixed(2)}%`;
    },

    formatDateTime(value) {
      if (!value) return "-";
      return String(value).replace("T", " ").slice(0, 16);
    },

    getFunnelStageLabel(stage) {
      const map = {
        pool: "可触达客户名单",
        sent: "已发送客户名单",
        opened: "已打开客户名单",
        replied: "已回复客户名单"
      };
      return map[stage] || "漏斗客户明细";
    },

    safeDisposeChart(chartKey) {
      if (this.charts[chartKey]) {
        this.charts[chartKey].dispose();
        this.charts[chartKey] = null;
      }
    },

    async fetchOverview() {
      this.loading = true;
      this.errorMessage = "";

      try {
        const resp = await this.requestJson(`${this.apiBase}/dashboard/overview`);
        const data = resp?.data || {};

        this.kpis = {
          ...this.kpis,
          ...(data.kpis || {})
        };

        this.industryData = Array.isArray(data.industry_distribution)
          ? data.industry_distribution
          : [];

        this.provinceData = Array.isArray(data.province_distribution)
          ? data.province_distribution
          : [];

        this.trend7d = Array.isArray(data.trend_7d)
          ? data.trend_7d
          : [];

        this.funnel = {
          ...this.funnel,
          ...(data.funnel || {})
        };

        this.loading = false;
        await nextTick();

        requestAnimationFrame(() => {
          this.initAllCharts();
        });
      } catch (error) {
        console.error("加载仪表盘失败：", error);
        this.errorMessage = error.message || "加载仪表盘失败";
        this.loading = false;
      }
    },

    initTrendChart() {
      const chartDom = document.getElementById("trendChart");
      if (!chartDom) return;

      this.safeDisposeChart("trend");
      this.charts.trend = echarts.init(chartDom);

      const xData = this.trend7d.map(item => (item.date || "").slice(5));
      const yData = this.trend7d.map(item => Number(item.value || 0));

      this.charts.trend.setOption({
        color: ["#f1652f", "#1b1b18", "#7e8f76", "#d0a05b", "#6f7ea8", "#b46f6f"],
        tooltip: {
          trigger: "axis"
        },
        grid: {
          left: 40,
          right: 20,
          top: 30,
          bottom: 40
        },
        xAxis: {
          type: "category",
          data: xData,
          axisLine: {
            lineStyle: {
              color: "#d7d6ce"
            }
          },
          axisLabel: {
            color: "#4d4d47"
          }
        },
        yAxis: {
          type: "value",
          minInterval: 1,
          axisLine: {
            show: false
          },
          splitLine: {
            lineStyle: {
              color: "#e6e5df"
            }
          },
          axisLabel: {
            color: "#787870"
          }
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
    },

    initIndustryChart() {
      const chartDom = document.getElementById("industryChart");
      if (!chartDom) return;

      this.safeDisposeChart("industry");
      this.charts.industry = echarts.init(chartDom);

      const chartData = this.industryData.length
        ? this.industryData
        : [{ name: "暂无数据", value: 0 }];

      this.charts.industry.setOption({
        color: ["#f1652f", "#1b1b18", "#7e8f76", "#d0a05b", "#6f7ea8", "#b46f6f"],
        tooltip: {
          trigger: "item"
        },
        legend: {
          bottom: 0,
          textStyle: {
            color: "#4d4d47"
          }
        },
        series: [
          {
            name: "行业分布",
            type: "pie",
            radius: ["42%", "70%"],
            center: ["50%", "45%"],
            avoidLabelOverlap: true,
            label: {
              show: true,
              formatter: "{b}\n{d}%"
            },
            data: chartData
          }
        ]
      });
    },

    initProvinceChart() {
      const chartDom = document.getElementById("provinceChart");
      if (!chartDom) return;

      this.safeDisposeChart("province");
      this.charts.province = echarts.init(chartDom);

      const yData = this.provinceData.length
        ? this.provinceData.map(item => item.name)
        : ["暂无数据"];

      const xData = this.provinceData.length
        ? this.provinceData.map(item => Number(item.value || 0))
        : [0];

      this.charts.province.setOption({
        color: ["#f1652f", "#1b1b18", "#7e8f76", "#d0a05b", "#6f7ea8", "#b46f6f"],
        tooltip: {
          trigger: "axis"
        },
        grid: {
          left: 90,
          right: 20,
          top: 20,
          bottom: 20
        },
        xAxis: {
          type: "value",
          minInterval: 1,
          axisLine: {
            show: false
          },
          splitLine: {
            lineStyle: {
              color: "#e6e5df"
            }
          },
          axisLabel: {
            color: "#787870"
          }
        },
        yAxis: {
          type: "category",
          data: yData,
          axisLine: {
            lineStyle: {
              color: "#d7d6ce"
            }
          },
          axisLabel: {
            color: "#4d4d47"
          }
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

      this.charts.province.off("click");
      this.charts.province.on("click", (params) => {
        if (params?.name) {
          this.openProvinceDetail(params.name);
        }
      });
    },

    initFunnelChart() {
      const chartDom = document.getElementById("funnelChart");
      if (!chartDom) return;

      this.safeDisposeChart("funnel");
      this.charts.funnel = echarts.init(chartDom);

      const funnelMax = Math.max(
        Number(this.funnel.pool || 0),
        Number(this.funnel.sent || 0),
        Number(this.funnel.opened || 0),
        Number(this.funnel.replied || 0),
        1
      );

      this.charts.funnel.setOption({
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
              { value: Number(this.funnel.pool || 0), name: "可触达客户" },
              { value: Number(this.funnel.sent || 0), name: "已发送客户" },
              { value: Number(this.funnel.opened || 0), name: "已打开客户" },
              { value: Number(this.funnel.replied || 0), name: "已回复客户" }
            ]
          }
        ]
      });

      this.charts.funnel.off("click");
      this.charts.funnel.on("click", (params) => {
        const name = params?.name || "";
        const map = {
          "可触达客户": "pool",
          "已发送客户": "sent",
          "已打开客户": "opened",
          "已回复客户": "replied"
        };
        if (map[name]) {
          this.openFunnelDetail(map[name]);
        }
      });
    },

    async openProvinceDetail(province) {
      this.currentProvince = province;
      this.provinceDetailVisible = true;
      this.provinceDetailLoading = true;
      this.provinceCityData = [];
      document.body.style.overflow = "hidden";

      try {
        const resp = await this.requestJson(
          `${this.apiBase}/dashboard/province-detail?province=${encodeURIComponent(province)}`
        );

        this.provinceCityData = Array.isArray(resp?.data?.city_distribution)
          ? resp.data.city_distribution
          : [];

        await nextTick();

        requestAnimationFrame(() => {
          this.initProvinceDetailChart();
        });
      } catch (error) {
        console.error("加载省份城市明细失败：", error);
        alert(error.message || "加载省份城市明细失败");
      } finally {
        this.provinceDetailLoading = false;
      }
    },

    closeProvinceDetail() {
      this.provinceDetailVisible = false;
      this.provinceDetailLoading = false;
      this.currentProvince = "";
      this.provinceCityData = [];
      this.safeDisposeChart("provinceDetail");
      document.body.style.overflow = "";
    },

    initProvinceDetailChart() {
      const chartDom = document.getElementById("provinceDetailChart");
      if (!chartDom) return;

      this.safeDisposeChart("provinceDetail");
      this.charts.provinceDetail = echarts.init(chartDom);

      const yData = this.provinceCityData.length
        ? this.provinceCityData.map(item => item.name)
        : ["暂无数据"];

      const xData = this.provinceCityData.length
        ? this.provinceCityData.map(item => Number(item.value || 0))
        : [0];

      this.charts.provinceDetail.setOption({
        color: ["#f1652f", "#1b1b18", "#7e8f76", "#d0a05b", "#6f7ea8", "#b46f6f"],
        tooltip: {
          trigger: "axis"
        },
        grid: {
          left: 90,
          right: 20,
          top: 20,
          bottom: 20
        },
        xAxis: {
          type: "value",
          minInterval: 1,
          axisLine: {
            show: false
          },
          splitLine: {
            lineStyle: {
              color: "#e6e5df"
            }
          },
          axisLabel: {
            color: "#787870"
          }
        },
        yAxis: {
          type: "category",
          data: yData,
          axisLine: {
            lineStyle: {
              color: "#d7d6ce"
            }
          },
          axisLabel: {
            color: "#4d4d47"
          }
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
    },


    async openFunnelDetail(stage = "opened") {
      this.funnelDetailStage = stage;
      this.funnelDetailVisible = true;
      this.funnelRows = [];
      this.funnelTotal = 0;
      this.funnelTotalPages = 0;
      document.body.style.overflow = "hidden";
      await this.fetchFunnelDetail(1);
    },

    closeFunnelDetail() {
      this.funnelDetailVisible = false;
      this.funnelDetailLoading = false;
      this.funnelRows = [];
      this.funnelTotal = 0;
      this.funnelTotalPages = 0;
      document.body.style.overflow = "";
    },

    clearFunnelDateFilter() {
      this.funnelDateFrom = "";
      this.funnelDateTo = "";
      this.fetchFunnelDetail(1);
    },

    async fetchFunnelDetail(page = 1) {
      this.funnelDetailLoading = true;
      this.funnelPage = page;

      const params = new URLSearchParams();
      params.set("stage", this.funnelDetailStage || "opened");
      params.set("page", String(this.funnelPage));
      params.set("page_size", String(this.funnelPageSize));
      if (this.funnelDateFrom) params.set("date_from", this.funnelDateFrom);
      if (this.funnelDateTo) params.set("date_to", this.funnelDateTo);

      try {
        const resp = await this.requestJson(`${this.apiBase}/dashboard/funnel-detail?${params.toString()}`);
        const data = resp?.data || {};
        this.funnelRows = Array.isArray(data.items) ? data.items : [];
        this.funnelTotal = Number(data.total || 0);
        this.funnelTotalPages = Number(data.total_pages || 0);
        this.funnelPage = Number(data.page || page);
      } catch (error) {
        console.error("加载漏斗客户明细失败：", error);
        alert(error.message || "加载漏斗客户明细失败");
      } finally {
        this.funnelDetailLoading = false;
      }
    },

    initAllCharts() {
      this.initTrendChart();
      this.initIndustryChart();
      this.initProvinceChart();
      this.initFunnelChart();
    },

    handleResize() {
      if (this.charts.trend) this.charts.trend.resize();
      if (this.charts.industry) this.charts.industry.resize();
      if (this.charts.province) this.charts.province.resize();
      if (this.charts.funnel) this.charts.funnel.resize();
      if (this.charts.provinceDetail) this.charts.provinceDetail.resize();
    }
  },

  async mounted() {
    await this.fetchOverview();
    window.addEventListener("resize", this.handleResize);
  },

  beforeUnmount() {
    window.removeEventListener("resize", this.handleResize);

    this.safeDisposeChart("trend");
    this.safeDisposeChart("industry");
    this.safeDisposeChart("province");
    this.safeDisposeChart("funnel");
    this.safeDisposeChart("provinceDetail");
    document.body.style.overflow = "";
  }
}).mount("#dashboardApp");