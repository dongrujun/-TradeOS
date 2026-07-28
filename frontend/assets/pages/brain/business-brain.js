window.TradeOSApp = window.TradeOSApp || {};

window.TradeOSApp.createBusinessBrainModule = function createBusinessBrainModule() {
  const lines = (value) => String(value || "")
    .replace(/；/g, "\n")
    .replace(/;/g, "\n")
    .split(/\n+/)
    .map((item) => item.trim())
    .filter(Boolean);

  const lineText = (value) => Array.isArray(value) ? value.join("\n") : "";

  const emptyProduct = () => ({
    name: "",
    category: "",
    description: "",
    aliases_text: "",
    applications_text: "",
    customer_types_text: "",
    problems_solved_text: "",
    strengths_text: "",
    certifications_text: "",
    price_range: "",
    moq: "",
    delivery_cycle: ""
  });

  const emptyProfile = () => ({
    company_name: "",
    brand_name: "",
    company_type: "",
    website: "",
    country: "China",
    established_year: "",
    employee_scale: "",
    factory_scale: "",
    company_intro: "",
    export_markets_text: "",
    products: [emptyProduct()],
    target_markets_text: "",
    target_industries_text: "",
    preferred_buyer_types_text: "",
    target_contact_roles_text: "",
    excluded_company_types_text: "",
    excluded_keywords_text: "",
    discovery_notes: "",
    company_strengths_text: "",
    certifications_text: "",
    proof_points_text: "",
    customer_cases_text: "",
    trade_terms_text: "",
    payment_terms_text: "",
    moq: "",
    delivery_lead_time: "",
    warranty: "",
    sample_policy: "",
    customization_policy: "",
    after_sales_policy: "",
    default_email_language: "English",
    marketing_tone: "专业、简洁、可信",
    marketing_guardrails_text: "",
    marketing_assets: [],
    sender: {
      name: "",
      title: "International Sales",
      email: "",
      whatsapp: "",
      phone: ""
    }
  });

  function toUiProfile(raw) {
    const profile = { ...emptyProfile(), ...(raw || {}) };
    profile.sender = { ...emptyProfile().sender, ...(raw?.sender || {}) };
    profile.products = Array.isArray(raw?.products) && raw.products.length
      ? raw.products.map((item) => ({
          ...emptyProduct(),
          ...item,
          aliases_text: lineText(item.aliases),
          applications_text: lineText(item.applications),
          customer_types_text: lineText(item.customer_types),
          problems_solved_text: lineText(item.problems_solved),
          strengths_text: lineText(item.strengths),
          certifications_text: lineText(item.certifications)
        }))
      : [emptyProduct()];
    profile.export_markets_text = lineText(raw?.export_markets);
    profile.target_markets_text = lineText(raw?.target_markets);
    profile.target_industries_text = lineText(raw?.target_industries);
    profile.preferred_buyer_types_text = lineText(raw?.preferred_buyer_types);
    profile.target_contact_roles_text = lineText(raw?.target_contact_roles);
    profile.excluded_company_types_text = lineText(raw?.excluded_company_types);
    profile.excluded_keywords_text = lineText(raw?.excluded_keywords);
    profile.company_strengths_text = lineText(raw?.company_strengths);
    profile.certifications_text = lineText(raw?.certifications);
    profile.proof_points_text = lineText(raw?.proof_points);
    profile.customer_cases_text = lineText(raw?.customer_cases);
    profile.trade_terms_text = lineText(raw?.trade_terms);
    profile.payment_terms_text = lineText(raw?.payment_terms);
    profile.marketing_guardrails_text = lineText(raw?.marketing_guardrails);
    profile.marketing_assets = Array.isArray(raw?.marketing_assets) ? raw.marketing_assets : [];
    return profile;
  }

  function toPayload(profile) {
    return {
      company_name: String(profile.company_name || "").trim(),
      brand_name: String(profile.brand_name || "").trim(),
      company_type: String(profile.company_type || "").trim(),
      website: String(profile.website || "").trim(),
      country: String(profile.country || "China").trim(),
      established_year: String(profile.established_year || "").trim(),
      employee_scale: String(profile.employee_scale || "").trim(),
      factory_scale: String(profile.factory_scale || "").trim(),
      company_intro: String(profile.company_intro || "").trim(),
      export_markets: lines(profile.export_markets_text),
      products: (profile.products || [])
        .map((item) => ({
          name: String(item.name || "").trim(),
          category: String(item.category || "").trim(),
          description: String(item.description || "").trim(),
          aliases: lines(item.aliases_text),
          applications: lines(item.applications_text),
          customer_types: lines(item.customer_types_text),
          problems_solved: lines(item.problems_solved_text),
          strengths: lines(item.strengths_text),
          certifications: lines(item.certifications_text),
          price_range: String(item.price_range || "").trim(),
          moq: String(item.moq || "").trim(),
          delivery_cycle: String(item.delivery_cycle || "").trim()
        }))
        .filter((item) => item.name),
      target_markets: lines(profile.target_markets_text),
      target_industries: lines(profile.target_industries_text),
      preferred_buyer_types: lines(profile.preferred_buyer_types_text),
      target_contact_roles: lines(profile.target_contact_roles_text),
      excluded_company_types: lines(profile.excluded_company_types_text),
      excluded_keywords: lines(profile.excluded_keywords_text),
      discovery_notes: String(profile.discovery_notes || "").trim(),
      company_strengths: lines(profile.company_strengths_text),
      certifications: lines(profile.certifications_text),
      proof_points: lines(profile.proof_points_text),
      customer_cases: lines(profile.customer_cases_text),
      trade_terms: lines(profile.trade_terms_text),
      payment_terms: lines(profile.payment_terms_text),
      moq: String(profile.moq || "").trim(),
      delivery_lead_time: String(profile.delivery_lead_time || "").trim(),
      warranty: String(profile.warranty || "").trim(),
      sample_policy: String(profile.sample_policy || "").trim(),
      customization_policy: String(profile.customization_policy || "").trim(),
      after_sales_policy: String(profile.after_sales_policy || "").trim(),
      default_email_language: String(profile.default_email_language || "English").trim(),
      marketing_tone: String(profile.marketing_tone || "专业、简洁、可信").trim(),
      marketing_guardrails: lines(profile.marketing_guardrails_text),
      marketing_assets: Array.isArray(profile.marketing_assets) ? profile.marketing_assets : [],
      sender: {
        name: String(profile.sender?.name || "").trim(),
        title: String(profile.sender?.title || "International Sales").trim(),
        email: String(profile.sender?.email || "").trim(),
        whatsapp: String(profile.sender?.whatsapp || "").trim(),
        phone: String(profile.sender?.phone || "").trim()
      }
    };
  }

  const module = Vue.reactive({
    brainSection: "marketing",
    brainLoading: false,
    brainSaving: false,
    brainLoaded: false,
    brainNotice: "",
    brainNoticeType: "info",
    brainCompletion: 0,
    brainSectionStatus: {},
    businessBrain: emptyProfile(),
    marketingGenerating: false,
    marketingSaving: false,
    marketingRequest: {
      channel: "email",
      objective: "first_touch",
      target_market: "",
      target_customer: "",
      target_contact_role: "",
      product_name: "",
      tone: "",
      language: "",
      extra_instruction: ""
    },
    marketingResult: null,

    setBrainNotice(text, type = "info") {
      module.brainNotice = text;
      module.brainNoticeType = type;
      window.TradeOSToast?.(text, type === "error" ? "danger" : type);
    },

    async requestBrainJson(url, options = {}) {
      const response = await fetch(url, {
        headers: {
          "Content-Type": "application/json",
          ...(options.headers || {})
        },
        ...options
      });
      const text = await response.text();
      let data = {};
      try {
        data = text ? JSON.parse(text) : {};
      } catch (_) {
        throw new Error("企业大脑接口返回格式异常");
      }
      if (!response.ok || data.success === false) {
        throw new Error(data.detail || data.message || `请求失败：${response.status}`);
      }
      return data;
    },

    async loadBusinessBrain(force = false) {
      if (module.brainLoading || (module.brainLoaded && !force)) return;
      module.brainLoading = true;
      try {
        const result = await module.requestBrainJson("/api/settings/business-profile");
        module.businessBrain = toUiProfile(result.data || {});
        module.brainCompletion = Number(result.data?.completion_score || 0);
        module.brainSectionStatus = result.data?.section_status || {};
        if (!module.marketingRequest.product_name) {
          module.marketingRequest.product_name = module.businessBrain.products?.[0]?.name || "";
        }
        module.marketingRequest.language = module.businessBrain.default_email_language || "English";
        module.marketingRequest.tone = module.businessBrain.marketing_tone || "专业、简洁、可信";
        module.brainLoaded = true;
        module.brainNotice = "";
      } catch (error) {
        module.setBrainNotice(error.message || "读取企业大脑失败", "error");
      } finally {
        module.brainLoading = false;
      }
    },

    async saveBusinessBrain(options = {}) {
      if (module.brainSaving) return false;
      module.brainSaving = true;
      try {
        const result = await module.requestBrainJson("/api/settings/business-profile", {
          method: "PUT",
          body: JSON.stringify(toPayload(module.businessBrain))
        });
        module.businessBrain = toUiProfile(result.data || {});
        module.brainCompletion = Number(result.data?.completion_score || 0);
        module.brainSectionStatus = result.data?.section_status || {};
        if (!options.silent) {
          module.setBrainNotice("企业大脑已保存，客户发现与邮件生成将读取最新数据。", "success");
        }
        return true;
      } catch (error) {
        module.setBrainNotice(error.message || "保存企业大脑失败", "error");
        return false;
      } finally {
        module.brainSaving = false;
      }
    },

    addBrainProduct() {
      module.businessBrain.products.push(emptyProduct());
    },

    removeBrainProduct(index) {
      if (module.businessBrain.products.length <= 1) {
        module.businessBrain.products = [emptyProduct()];
        return;
      }
      module.businessBrain.products.splice(index, 1);
      if (!module.businessBrain.products.some((item) => item.name === module.marketingRequest.product_name)) {
        module.marketingRequest.product_name = module.businessBrain.products[0]?.name || "";
      }
    },

    async generateMarketingCopy() {
      if (module.marketingGenerating) return;
      const saved = await module.saveBusinessBrain({ silent: true });
      if (!saved) return;
      if (!module.marketingRequest.product_name) {
        module.setBrainNotice("请先选择一个产品。", "error");
        return;
      }
      module.marketingGenerating = true;
      module.marketingResult = null;
      try {
        const result = await module.requestBrainJson("/api/settings/business-profile/generate-copy", {
          method: "POST",
          body: JSON.stringify(module.marketingRequest)
        });
        module.marketingResult = result.data || null;
        module.setBrainNotice("营销话术已根据企业大脑生成。", "success");
      } catch (error) {
        module.setBrainNotice(error.message || "生成营销话术失败", "error");
      } finally {
        module.marketingGenerating = false;
      }
    },

    async saveMarketingCopy() {
      if (!module.marketingResult || module.marketingSaving) return;
      module.marketingSaving = true;
      try {
        const item = {
          id: `${Date.now()}`,
          title: module.marketingResult.subject || "营销话术",
          channel: module.marketingRequest.channel,
          objective: module.marketingRequest.objective,
          product_name: module.marketingResult.product_name || module.marketingRequest.product_name,
          target_market: module.marketingRequest.target_market,
          target_customer: module.marketingRequest.target_customer,
          language: module.marketingResult.language || module.marketingRequest.language,
          subject: module.marketingResult.subject || "",
          body: module.marketingResult.body || "",
          created_at: new Date().toISOString()
        };
        module.businessBrain.marketing_assets = [
          ...(module.businessBrain.marketing_assets || []),
          item
        ].slice(-50);
        const saved = await module.saveBusinessBrain({ silent: true });
        if (saved) module.setBrainNotice("已保存为企业标准话术。", "success");
      } finally {
        module.marketingSaving = false;
      }
    },

    copyMarketingText() {
      if (!module.marketingResult) return;
      const text = [module.marketingResult.subject, module.marketingResult.body]
        .filter(Boolean)
        .join("\n\n");
      navigator.clipboard?.writeText(text).then(() => {
        module.setBrainNotice("营销话术已复制。", "success");
      }).catch(() => {
        module.setBrainNotice("复制失败，请手动选择文本。", "error");
      });
    }
  });

  return module;
};
