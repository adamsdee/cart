import "./styles.css";

const API_BASE_URL = import.meta.env.VITE_CART_TITAN_API_URL || "http://127.0.0.1:8000";

localStorage.removeItem("cartTitanToken");
sessionStorage.removeItem("cartTitanToken");

const readCookie = (name) =>
  document.cookie
    .split("; ")
    .find((part) => part.startsWith(`${name}=`))
    ?.split("=")
    .slice(1)
    .join("=") || "";

const state = {
  user: null,
  page: "overview",
  settingsSection: "providers",
  diagnosticsSection: "quoteAudits",
  orderBucket: "needs_printing",
  deliveryBucket: "ready",
  financeBucket: "finance_all",
  orderLimit: 25,
  deliveryLimit: 25,
  financeLimit: 25,
  diagnosticsLimit: 25,
  orderOffset: 0,
  deliveryOffset: 0,
  financeOffset: 0,
  diagnosticsOffset: 0,
  search: "",
  diagnosticsFilters: {
    storeCode: "",
    statusCode: "",
    mismatchOnly: false,
  },
  settingsLimit: 8,
  settingsSectionSearch: {
    providers: "",
    deliveryRules: "",
    fallbackRules: "",
    sameDayPolicies: "",
    integrations: "",
  },
  settingsSectionOffset: {
    providers: 0,
    deliveryRules: 0,
    fallbackRules: 0,
    sameDayPolicies: 0,
    integrations: 0,
  },
  selectedOrderIds: new Set(),
  selectedFinanceIds: new Set(),
  activeOrderId: null,
  activeDetail: null,
  activeTimeline: [],
  deliveryAssignmentOptions: null,
  overview: null,
  orderQueue: null,
  deliveryQueue: null,
  financeQueue: null,
  settingsProviders: null,
  settingsProviderMeta: null,
  settingsDeliveryRules: null,
  settingsDeliveryRulesMeta: null,
  settingsFallbackRules: null,
  settingsFallbackRulesMeta: null,
  settingsSameDayPolicies: null,
  settingsSameDayPoliciesMeta: null,
  settingsIntegrations: null,
  settingsIntegrationsMeta: null,
  diagnosticsQuoteAudits: null,
  activeProviderCode: null,
  activeProviderDetail: null,
  activeProviderMode: null,
  activeSettingsRecordId: null,
  activeSettingsDetail: null,
  activeSettingsMode: null,
  activeDiagnosticAuditId: null,
  activeDiagnosticAuditDetail: null,
  providerContractUpload: null,
  loading: false,
  error: "",
  quickPickFeedback: "",
  quickPickOpen: false,
  accountMenuOpen: false,
};

const app = document.querySelector("#app");

if (!app) {
  throw new Error("Cart Titan app root was not found");
}

const navItems = [
  { key: "overview", label: "Overview" },
  { key: "orders", label: "Orders" },
  { key: "deliveries", label: "Logistics" },
  { key: "reports", label: "Finance review" },
  { key: "exports", label: "Exports" },
];

const can = (permission) => state.user?.permissions?.includes(permission);
const canOverrideOrderStatus = () => can("order.status.override");
const canFinanceLane = () =>
  can("payment_verification.review") ||
  can("payment_status.read") ||
  can("settlement_status.read") ||
  can("payment_reference.read") ||
  can("refund.initiate") ||
  can("refund.approve");
const isHeadOps = () => state.user?.role_codes?.includes("head_ops");
const canManageSettings = () => can("admin.settings") || isHeadOps();
const pagePaths = {
  overview: "/",
  orders: "/orders",
  deliveries: "/logistics",
  reports: "/finance-review",
  exports: "/exports",
  settings: "/settings",
  diagnostics: "/diagnostics",
};
const pageAccess = {
  overview: () => true,
  orders: () => can("queue.read"),
  deliveries: () => can("provider.assign") || can("provider_status.update") || can("handover.record") || can("proof.capture"),
  reports: () => canFinanceLane(),
  exports: () => can("queue.read"),
  settings: () => canManageSettings(),
  diagnostics: () => can("view_cart_titan_diagnostics"),
};

const financePaymentMethodOptions = [
  { value: "card", label: "Card" },
  { value: "bank_transfer", label: "Bank transfer" },
  { value: "ussd", label: "USSD" },
  { value: "wallet", label: "Wallet" },
  { value: "cash", label: "Cash" },
  { value: "pos", label: "POS" },
  { value: "manual_other", label: "Other manual method" },
];

const financeCurrencyOptions = ["NGN", "USD", "GBP", "EUR"];

const financePaymentStatusOptions = [
  { value: "success", label: "Success" },
  { value: "paid", label: "Paid" },
  { value: "captured", label: "Captured" },
  { value: "pending_settlement", label: "Pending settlement" },
  { value: "settled", label: "Settled" },
  { value: "settlement_exception", label: "Settlement exception" },
  { value: "manually_reconciled", label: "Manually reconciled" },
];

const financeSettlementStatusOptions = [
  { value: "", label: "No explicit settlement yet" },
  { value: "pending_settlement", label: "Pending settlement" },
  { value: "settled", label: "Settled" },
  { value: "settlement_exception", label: "Settlement exception" },
  { value: "manually_reconciled", label: "Manually reconciled" },
];

const renderOptions = (options, currentValue) =>
  options
    .map((option) => `<option value="${option.value}" ${selectedAttr(currentValue, option.value)}>${option.label}</option>`)
    .join("");

const settingsSectionConfig = {
  providers: {
    label: "Delivery partners",
    listEndpoint: "/settings/providers",
    metaEndpoint: "/settings/providers/meta",
    detailEndpoint: (id) => `/settings/providers/${id}`,
    createEndpoint: "/settings/providers",
    updateEndpoint: (id) => `/settings/providers/${id}`,
  },
  deliveryRules: {
    label: "Delivery rules",
    listEndpoint: "/settings/delivery-rules",
    metaEndpoint: "/settings/delivery-rules/meta",
    detailEndpoint: (id) => `/settings/delivery-rules/${id}`,
    createEndpoint: null,
    updateEndpoint: (id) => `/settings/delivery-rules/${id}`,
  },
  fallbackRules: {
    label: "Fallback rules",
    listEndpoint: "/settings/fallback-rules",
    metaEndpoint: "/settings/fallback-rules/meta",
    detailEndpoint: (id) => `/settings/fallback-rules/${id}`,
    createEndpoint: null,
    updateEndpoint: (id) => `/settings/fallback-rules/${id}`,
  },
  sameDayPolicies: {
    label: "Same-day policy",
    listEndpoint: "/settings/same-day-policies",
    metaEndpoint: "/settings/same-day-policies/meta",
    detailEndpoint: (id) => `/settings/same-day-policies/${id}`,
    createEndpoint: null,
    updateEndpoint: (id) => `/settings/same-day-policies/${id}`,
  },
  integrations: {
    label: "Integrations",
    listEndpoint: "/settings/integrations",
    metaEndpoint: "/settings/integrations/meta",
    detailEndpoint: (id) => `/settings/integrations/${id}`,
    createEndpoint: "/settings/integrations",
    updateEndpoint: (id) => `/settings/integrations/${id}`,
  },
};

const canAccessPage = (page) => (pageAccess[page] ? pageAccess[page]() : false);
const visibleNavItems = () => navItems.filter((item) => canAccessPage(item.key));
const firstAccessiblePage = () => navItems.find((item) => canAccessPage(item.key))?.key || "overview";
const pageFromPath = (pathname) => Object.entries(pagePaths).find(([, path]) => path === pathname)?.[0] || "overview";
const syncPageFromLocation = () => {
  state.page = pageFromPath(window.location.pathname);
};
const syncLocationForPage = (page) => {
  const nextPath = pagePaths[page] || "/";
  if (window.location.pathname !== nextPath) {
    window.history.pushState({}, "", nextPath);
  }
};

const money = (value) => {
  if (value === null || value === undefined || value === "") return "—";
  return `₦${Number(value).toLocaleString("en-NG", { maximumFractionDigits: 2 })}`;
};

const escapeHtml = (value) =>
  String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");

const titleCase = (value) => String(value || "").replaceAll("_", " ").replace(/\b\w/g, (char) => char.toUpperCase());
const selectedAttr = (value, expected) => (String(value || "") === String(expected) ? "selected" : "");
const workflowStatusOrder = ["needs_printing", "ready_to_pack", "picked", "ready"];
const workflowStatusDescriptions = {
  needs_printing: "Slip not printed yet.",
  ready_to_pack: "Printed and waiting on the packing floor.",
  picked: "Packed by picker and waiting for QC.",
  ready: "QC-approved and ready for dispatch.",
};
const timelineEventLabels = {
  slip_printed: "Slip printed",
  order_picked: "Marked picked",
  qc_passed: "QC passed",
  qc_failed: "Returned for rework",
  status_overridden: "Status override",
  sent_to_finance_review: "Sent to finance review",
  finance_note_added: "Finance note added",
};
const timelineEventTone = {
  slip_printed: "neutral",
  order_picked: "warning",
  qc_passed: "success",
  qc_failed: "danger",
  status_overridden: "warning",
};
const formatDateTime = (value) => {
  if (!value) return "—";
  return new Date(value).toLocaleString("en-NG", {
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
};
const getTimelineOccurredAt = (event) => event?.occurred_at || event?.created_at || null;
const getTimelineActor = (event) => event?.actor_name || event?.actor || "System";
const getOrderCreatedAt = (detail, timeline) => {
  const timelineDates = (timeline || []).map((event) => getTimelineOccurredAt(event)).filter(Boolean).sort();
  return timelineDates[0] || detail?.created_at || null;
};
const getLatestSlipPrintEvent = (timeline) => (timeline || []).find((event) => event.event_type === "slip_printed") || null;

const getGreeting = () => {
  const hour = new Date().getHours();
  if (hour < 12) return "Good morning";
  if (hour < 17) return "Good afternoon";
  return "Good evening";
};

const getFirstName = () => (state.user?.name || "Operator").split(" ")[0];

const api = async (path, options = {}) => {
  const { allowUnauthorized = false, headers = {}, ...rest } = options;
  const method = (rest.method || "GET").toUpperCase();
  const csrfToken = readCookie("cart_titan_csrf");
  const isFormBody = rest.body instanceof FormData;
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...rest,
    credentials: "include",
    headers: {
      ...(isFormBody ? {} : { "Content-Type": "application/json" }),
      ...(method !== "GET" && method !== "HEAD" && method !== "OPTIONS" && csrfToken ? { "X-CSRF-Token": csrfToken } : {}),
      ...headers,
    },
  });

  if (response.status === 401) {
    if (allowUnauthorized) return null;
    state.user = null;
    state.loading = false;
    render();
    throw new Error("Session expired. Sign in again.");
  }

  const text = await response.text();
  const body = text ? JSON.parse(text) : null;
  if (!response.ok) {
    throw new Error(body?.detail || "Request failed");
  }
  return body;
};

const apiBinary = async (path, options = {}) => {
  const { allowUnauthorized = false, headers = {}, ...rest } = options;
  const method = (rest.method || "GET").toUpperCase();
  const csrfToken = readCookie("cart_titan_csrf");
  const isFormBody = rest.body instanceof FormData;
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...rest,
    credentials: "include",
    headers: {
      ...(isFormBody ? {} : { "Content-Type": "application/json" }),
      ...(method !== "GET" && method !== "HEAD" && method !== "OPTIONS" && csrfToken ? { "X-CSRF-Token": csrfToken } : {}),
      ...headers,
    },
  });

  if (response.status === 401) {
    if (allowUnauthorized) return null;
    state.user = null;
    state.loading = false;
    render();
    throw new Error("Session expired. Sign in again.");
  }

  if (!response.ok) {
    const text = await response.text();
    let detail = "Request failed";
    if (text) {
      try {
        detail = JSON.parse(text)?.detail || detail;
      } catch {
        detail = text;
      }
    }
    throw new Error(detail);
  }

  return {
    blob: await response.blob(),
    contentDisposition: response.headers.get("Content-Disposition") || "",
  };
};

const setLoading = (loading) => {
  state.loading = loading;
  render();
};

const resetOrderPager = () => {
  state.orderOffset = 0;
};

const resetDeliveryPager = () => {
  state.deliveryOffset = 0;
};

const resetFinancePager = () => {
  state.financeOffset = 0;
};

const resetFinanceSelection = () => {
  state.selectedFinanceIds.clear();
};

const resetDiagnosticsPager = () => {
  state.diagnosticsOffset = 0;
};

const resetProviderPager = () => {
  state.settingsSectionOffset.providers = 0;
};

const resetSettingsPager = (section = state.settingsSection) => {
  state.settingsSectionOffset[section] = 0;
};

const currentSettingsSearch = () => state.settingsSectionSearch[state.settingsSection] || "";
const setCurrentSettingsSearch = (value) => {
  state.settingsSectionSearch[state.settingsSection] = value;
};
const currentSettingsOffset = () => state.settingsSectionOffset[state.settingsSection] || 0;
const setCurrentSettingsOffset = (value) => {
  state.settingsSectionOffset[state.settingsSection] = Math.max(0, value);
};
const currentSettingsList = () =>
  (
    {
      providers: state.settingsProviders,
      deliveryRules: state.settingsDeliveryRules,
      fallbackRules: state.settingsFallbackRules,
      sameDayPolicies: state.settingsSameDayPolicies,
      integrations: state.settingsIntegrations,
    }[state.settingsSection] || { items: [] }
  ).items || [];
const currentSettingsMeta = () =>
  ({
    providers: state.settingsProviderMeta,
    deliveryRules: state.settingsDeliveryRulesMeta,
    fallbackRules: state.settingsFallbackRulesMeta,
    sameDayPolicies: state.settingsSameDayPoliciesMeta,
    integrations: state.settingsIntegrationsMeta,
  }[state.settingsSection] || {});
const clearSettingsDrawer = () => {
  state.activeProviderCode = null;
  state.activeProviderDetail = null;
  state.activeProviderMode = null;
  state.activeSettingsRecordId = null;
  state.activeSettingsDetail = null;
  state.activeSettingsMode = null;
  resetProviderContractUpload();
};

const resetProviderContractUpload = () => {
  state.providerContractUpload = {
    file: null,
    fileName: "",
    note: "",
    contractId: null,
    status: "idle",
    error: "",
  };
};

resetProviderContractUpload();

const safeRun = async (task, options = {}) => {
  const { showBusy = true } = options;
  state.error = "";
  try {
    if (showBusy) setLoading(true);
    await task();
  } catch (error) {
    state.error = error.message || "Something went wrong";
  } finally {
    if (showBusy) {
      state.loading = false;
      render();
    }
  }
};

const loadCurrentPageData = async () => {
  if (state.page === "overview") {
    state.overview = await api("/overview");
    state.orderQueue = await api("/orders?bucket=needs_printing&limit=6");
    state.deliveryQueue = await api("/deliveries?bucket=ready&limit=6");
    return;
  }

  if (state.page === "deliveries") {
    state.deliveryQueue = await api(
      `/deliveries?bucket=${state.deliveryBucket}&search=${encodeURIComponent(state.search)}&limit=${state.deliveryLimit}&offset=${state.deliveryOffset}`,
    );
    return;
  }

  if (state.page === "orders") {
    state.orderQueue = await api(`/orders?bucket=${state.orderBucket}&search=${encodeURIComponent(state.search)}&limit=${state.orderLimit}&offset=${state.orderOffset}`);
    return;
  }

  if (state.page === "reports") {
    state.financeQueue = await api(
      `/orders?bucket=${state.financeBucket}&search=${encodeURIComponent(state.search)}&limit=${state.financeLimit}&offset=${state.financeOffset}`,
    );
    const visibleIds = new Set((state.financeQueue?.items || []).map((row) => row.id));
    [...state.selectedFinanceIds].forEach((id) => {
      if (!visibleIds.has(id)) state.selectedFinanceIds.delete(id);
    });
    return;
  }

  if (state.page === "settings") {
    const [providers, providerMeta, deliveryRules, deliveryRulesMeta, fallbackRules, fallbackRulesMeta, sameDayPolicies, sameDayPoliciesMeta, integrations, integrationsMeta] = await Promise.all([
      api("/settings/providers"),
      api("/settings/providers/meta"),
      api("/settings/delivery-rules"),
      api("/settings/delivery-rules/meta"),
      api("/settings/fallback-rules"),
      api("/settings/fallback-rules/meta"),
      api("/settings/same-day-policies"),
      api("/settings/same-day-policies/meta"),
      api("/settings/integrations"),
      api("/settings/integrations/meta"),
    ]);
    state.settingsProviders = providers;
    state.settingsProviderMeta = providerMeta;
    state.settingsDeliveryRules = deliveryRules;
    state.settingsDeliveryRulesMeta = deliveryRulesMeta;
    state.settingsFallbackRules = fallbackRules;
    state.settingsFallbackRulesMeta = fallbackRulesMeta;
    state.settingsSameDayPolicies = sameDayPolicies;
    state.settingsSameDayPoliciesMeta = sameDayPoliciesMeta;
    state.settingsIntegrations = integrations;
    state.settingsIntegrationsMeta = integrationsMeta;
    if (state.settingsSection === "providers" && state.activeProviderCode && state.activeProviderCode !== "__new__") {
      state.activeProviderDetail = await api(`/settings/providers/${state.activeProviderCode}`);
    }
    if (state.settingsSection !== "providers" && state.activeSettingsRecordId && state.activeSettingsRecordId !== "__new__") {
      state.activeSettingsDetail = await api(settingsSectionConfig[state.settingsSection].detailEndpoint(state.activeSettingsRecordId));
    }
    return;
  }

  if (state.page === "diagnostics") {
    const query = new URLSearchParams({
      limit: String(state.diagnosticsLimit),
      offset: String(state.diagnosticsOffset),
    });
    if (state.diagnosticsFilters.storeCode) query.set("store_code", state.diagnosticsFilters.storeCode);
    if (state.diagnosticsFilters.statusCode) query.set("status_code", state.diagnosticsFilters.statusCode);
    if (state.diagnosticsFilters.mismatchOnly) query.set("mismatch_only", "true");
    state.diagnosticsQuoteAudits = await api(`/diagnostics/quote-audits?${query.toString()}`);
    if (state.activeDiagnosticAuditId) {
      state.activeDiagnosticAuditDetail = await api(`/diagnostics/quote-audits/${state.activeDiagnosticAuditId}`);
    }
    return;
  }

  state.overview = state.overview || (await api("/overview"));
};

const refresh = async () => {
  await safeRun(async () => {
    const user = await api("/auth/me", { allowUnauthorized: true });
    if (!user) {
      state.user = null;
      return;
    }
    state.user = user;
    await loadCurrentPageData();
    if (state.activeOrderId) {
      state.activeDetail = await api(`/orders/${state.activeOrderId}`);
      state.activeTimeline = await api(`/orders/${state.activeOrderId}/timeline`);
      await loadDeliveryAssignmentOptions(state.activeOrderId, state.activeDetail);
    }
  });
};

const loadQueue = async () => {
  await safeRun(async () => {
    await loadCurrentPageData();
  });
};

const loadDeliveryAssignmentOptions = async (orderId, detail = state.activeDetail) => {
  if (!orderId || !detail) {
    state.deliveryAssignmentOptions = null;
    return;
  }
  const shouldLoad =
    detail.current_status === "ready" &&
    (can("provider.assign") || can("handover.record") || state.page === "deliveries");
  if (!shouldLoad) {
    state.deliveryAssignmentOptions = null;
    return;
  }
  state.deliveryAssignmentOptions = await api(`/deliveries/${orderId}/assignment-options`);
};

const navigate = async (page) => {
  if (!canAccessPage(page)) {
    state.error = "You do not have access to that workspace.";
    render();
    return;
  }
  state.accountMenuOpen = false;
  state.page = page;
  syncLocationForPage(page);
  state.search = "";
  resetOrderPager();
  resetDeliveryPager();
  resetFinancePager();
  resetFinanceSelection();
  state.activeOrderId = null;
  state.activeDetail = null;
  state.activeTimeline = [];
  state.deliveryAssignmentOptions = null;
  state.activeDiagnosticAuditId = null;
  state.activeDiagnosticAuditDetail = null;
  if (page !== "settings") {
    clearSettingsDrawer();
    state.settingsSectionSearch = { providers: "", deliveryRules: "", fallbackRules: "", sameDayPolicies: "", integrations: "" };
    state.settingsSectionOffset = { providers: 0, deliveryRules: 0, fallbackRules: 0, sameDayPolicies: 0, integrations: 0 };
  }
  if (page !== "diagnostics") {
    state.diagnosticsSection = "quoteAudits";
    state.diagnosticsFilters = { storeCode: "", statusCode: "", mismatchOnly: false };
    resetDiagnosticsPager();
  }
  await loadQueue();
};

const loadDetail = async (orderId) => {
  await safeRun(async () => {
    state.activeProviderCode = null;
    state.activeProviderDetail = null;
    state.activeProviderMode = null;
    resetProviderContractUpload();
    state.activeOrderId = orderId;
    state.activeDetail = await api(`/orders/${orderId}`);
    state.activeTimeline = await api(`/orders/${orderId}/timeline`);
    await loadDeliveryAssignmentOptions(orderId, state.activeDetail);
  });
};

const exportSelectedFinanceRows = () => {
  const rows = (state.financeQueue?.items || []).filter((row) => state.selectedFinanceIds.has(row.id));
  if (!rows.length) return;

  const headers = ["Order", "Customer", "Channel", "Payment Status", "Settlement Status", "Last Updated"];
  const escapeCell = (value) => `"${String(value ?? "").replaceAll('"', '""')}"`;
  const csv = [
    headers.join(","),
    ...rows.map((row) =>
      [
        row.external_order_ref,
        row.customer_name,
        titleCase(row.channel_code),
        titleCase(row.verification_status || row.payment_state),
        titleCase(row.settlement_status || "not_captured_yet"),
        new Date(row.latest_operational_event_at).toISOString(),
      ]
        .map(escapeCell)
        .join(","),
    ),
  ].join("\n");

  const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
  const url = window.URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `finance-${state.financeBucket}-${new Date().toISOString().slice(0, 10)}.csv`;
  document.body.append(link);
  link.click();
  link.remove();
  window.URL.revokeObjectURL(url);
};

const loadProviderDetail = async (providerCode) => {
  await safeRun(async () => {
    state.activeProviderCode = providerCode;
    state.activeProviderMode = providerCode ? "view" : null;
    state.activeSettingsRecordId = null;
    state.activeSettingsDetail = null;
    state.activeSettingsMode = null;
    resetProviderContractUpload();
    state.activeProviderDetail = providerCode && providerCode !== "__new__" ? await api(`/settings/providers/${providerCode}`) : null;
  });
};

const loadSettingsDetail = async (recordId) => {
  await safeRun(async () => {
    state.activeProviderCode = null;
    state.activeProviderDetail = null;
    state.activeProviderMode = null;
    state.activeSettingsRecordId = recordId;
    state.activeSettingsMode = recordId ? "view" : null;
    state.activeSettingsDetail =
      recordId && recordId !== "__new__" ? await api(settingsSectionConfig[state.settingsSection].detailEndpoint(recordId)) : null;
  });
};

const loadDiagnosticAuditDetail = async (auditId) => {
  await safeRun(async () => {
    state.activeProviderCode = null;
    state.activeProviderDetail = null;
    state.activeProviderMode = null;
    state.activeSettingsRecordId = null;
    state.activeSettingsDetail = null;
    state.activeSettingsMode = null;
    state.activeDiagnosticAuditId = auditId;
    state.activeDiagnosticAuditDetail = await api(`/diagnostics/quote-audits/${auditId}`);
  });
};

const serializeChecked = (form, name) =>
  Array.from(form.querySelectorAll(`[name="${name}"]:checked`)).map((input) => input.value);

const providerFormPayload = (form) => {
  const maybeCheckbox = (name) => {
    const field = form.querySelector(`[name="${name}"]`);
    return field ? field.checked : undefined;
  };

  return {
    provider_code: form.querySelector('[name="provider_code"]')?.value || "",
    provider_name: form.querySelector('[name="provider_name"]')?.value || "",
    provider_mode: form.querySelector('[name="provider_mode"]')?.value || "",
    service_codes: serializeChecked(form, "service_codes"),
    coverage_codes: serializeChecked(form, "coverage_codes"),
    fulfillment_method_codes: serializeChecked(form, "fulfillment_method_codes"),
    contact_name: form.querySelector('[name="contact_name"]')?.value || "",
    contact_email: form.querySelector('[name="contact_email"]')?.value || "",
    contact_phone: form.querySelector('[name="contact_phone"]')?.value || "",
    office_address: form.querySelector('[name="office_address"]')?.value || "",
    pickup_integration_mode: form.querySelector('[name="pickup_integration_mode"]')?.value || "none",
    delivery_integration_mode: form.querySelector('[name="delivery_integration_mode"]')?.value || "none",
    default_cost_policy: form.querySelector('[name="default_cost_policy"]')?.value || "",
    notes: form.querySelector('[name="notes"]')?.value || "",
    supports_api: maybeCheckbox("supports_api"),
    requires_manual_update: maybeCheckbox("requires_manual_update"),
    pickup_integration_configured: maybeCheckbox("pickup_integration_configured"),
    delivery_integration_configured: maybeCheckbox("delivery_integration_configured"),
    integration_enabled: maybeCheckbox("integration_enabled"),
  };
};

const splitTextareaList = (value) =>
  String(value || "")
    .split(/\n|,/)
    .map((item) => item.trim())
    .filter(Boolean);

const deliveryRuleFormPayload = (form) => ({
  customer_charge_amount: form.querySelector('[name="customer_charge_amount"]')?.value || "",
  currency_code: form.querySelector('[name="currency_code"]')?.value || "",
  priority: form.querySelector('[name="priority"]')?.value || "",
  is_allowed: Boolean(form.querySelector('[name="is_allowed"]')?.checked),
  source_note: form.querySelector('[name="source_note"]')?.value || "",
});

const fallbackRuleFormPayload = (form) => ({
  customer_charge_amount: form.querySelector('[name="customer_charge_amount"]')?.value || "",
  currency_code: form.querySelector('[name="currency_code"]')?.value || "",
  source_note: form.querySelector('[name="source_note"]')?.value || "",
  requires_unresolved_area: Boolean(form.querySelector('[name="requires_unresolved_area"]')?.checked),
});

const sameDayPolicyFormPayload = (form) => ({
  cutoff_time_local: form.querySelector('[name="cutoff_time_local"]')?.value || "",
  source_note: form.querySelector('[name="source_note"]')?.value || "",
  weekday_numbers: serializeChecked(form, "weekday_numbers").map((value) => Number(value)),
});

const integrationFormPayload = (form) => ({
  connection_code: form.querySelector('[name="connection_code"]')?.value || "",
  connection_name: form.querySelector('[name="connection_name"]')?.value || "",
  store_code: form.querySelector('[name="store_code"]')?.value || "",
  purpose_code: form.querySelector('[name="purpose_code"]')?.value || "",
  purpose_label: form.querySelector('[name="purpose_label"]')?.value || "",
  update_method: form.querySelector('[name="update_method"]')?.value || "",
  status_code: form.querySelector('[name="status_code"]')?.value || "",
  backend_secret_configured: Boolean(form.querySelector('[name="backend_secret_configured"]')?.checked),
  integration_enabled: Boolean(form.querySelector('[name="integration_enabled"]')?.checked),
  provider_code: form.querySelector('[name="provider_code"]')?.value || "",
  last_checked_at: form.querySelector('[name="last_checked_at"]')?.value || "",
  notes: form.querySelector('[name="notes"]')?.value || "",
});

const financePaymentFormPayload = (form) => {
  const settlementStatus = form.querySelector('[name="settlement_status"]')?.value || "";
  const amountCaptured = form.querySelector('[name="amount_captured"]')?.value?.trim() || "";
  return {
    payment_provider_code: "manual_review",
    payment_method_code: form.querySelector('[name="payment_method_code"]')?.value || "",
    provider_transaction_ref: form.querySelector('[name="provider_transaction_ref"]')?.value || "",
    amount_captured: amountCaptured || null,
    currency_code: form.querySelector('[name="currency_code"]')?.value || state.activeDetail?.currency_code || "NGN",
    payment_status: form.querySelector('[name="payment_status"]')?.value || "success",
    verification_status: form.querySelector('[name="verification_status"]')?.value || "verified",
    verification_source: "finance_drawer",
    raw_reference_snapshot_json: settlementStatus ? { settlement_status: settlementStatus } : null,
  };
};

const deliveryAssignmentFormPayload = (form) => ({
  provider_code: form.querySelector('[name="provider_code"]')?.value || "",
  provider_mode: form.querySelector('[name="provider_mode"]')?.value || "",
  estimated_delivery_cost_amount: form.querySelector('[name="estimated_delivery_cost_amount"]')?.value?.trim() || null,
  note: form.querySelector('[name="note"]')?.value || "",
});

const deliveryHandoverFormPayload = (form) => ({
  handover_mode: form.querySelector('[name="handover_mode"]')?.value || "provider_dispatch",
  handover_party_type: form.querySelector('[name="handover_party_type"]')?.value || "provider",
  handover_party_ref: form.querySelector('[name="handover_party_ref"]')?.value || "",
  note: form.querySelector('[name="note"]')?.value || "",
});

const deliveryUpdateFormPayload = (form, submitterValue) => {
  const mappedInternalStatus = submitterValue === "delivery_exception" ? "delivery_exception" : "delivered";
  return {
    provider_code: form.querySelector('[name="provider_code"]')?.value || "",
    provider_assignment_id: form.querySelector('[name="provider_assignment_id"]')?.value || "",
    update_source_type: "internal_manual",
    provider_status_code: mappedInternalStatus === "delivered" ? "delivered" : "issue_reported",
    mapped_internal_status: mappedInternalStatus,
    submitted_by_ref: state.user?.email || "",
    submitted_by_display: state.user?.name || "",
    status_note: form.querySelector('[name="status_note"]')?.value || "",
    actual_delivery_cost_amount: form.querySelector('[name="actual_delivery_cost_amount"]')?.value?.trim() || null,
  };
};

const saveProvider = async (form) => {
  await safeRun(async () => {
    const payload = providerFormPayload(form);
    const path = state.activeProviderCode && state.activeProviderCode !== "__new__" ? `/settings/providers/${state.activeProviderCode}` : "/settings/providers";
    const method = state.activeProviderCode && state.activeProviderCode !== "__new__" ? "PATCH" : "POST";
    const detail = await api(path, { method, body: JSON.stringify(payload) });
    state.activeProviderCode = detail.provider_code;
    state.activeProviderMode = "view";
    state.settingsProviders = await api("/settings/providers");
    state.activeProviderDetail = await api(`/settings/providers/${detail.provider_code}`);
  });
};

const saveSettingsRecord = async (form) => {
  await safeRun(async () => {
    const section = state.settingsSection;
    const config = settingsSectionConfig[section];
    const payload =
      section === "deliveryRules"
        ? deliveryRuleFormPayload(form)
        : section === "fallbackRules"
          ? fallbackRuleFormPayload(form)
          : section === "sameDayPolicies"
            ? sameDayPolicyFormPayload(form)
          : integrationFormPayload(form);
    const isExisting = state.activeSettingsRecordId && state.activeSettingsRecordId !== "__new__";
    if (!isExisting && !config.createEndpoint) {
      throw new Error("New records are not supported in this screen yet.");
    }
    const path = isExisting ? config.updateEndpoint(state.activeSettingsRecordId) : config.createEndpoint;
    const method = isExisting ? "PATCH" : "POST";
    const detail = await api(path, { method, body: JSON.stringify(payload) });
    state.activeSettingsRecordId = detail.id;
    state.activeSettingsMode = "view";
    state.activeSettingsDetail = detail;
    await loadCurrentPageData();
  });
};

const saveFinanceNote = async (form) => {
  await safeRun(async () => {
    const note = form.querySelector('[name="note"]')?.value || "";
    await api(`/orders/${state.activeDetail.id}/finance-notes`, {
      method: "POST",
      body: JSON.stringify({ note }),
    });
    await refresh();
  });
};

const saveFinancePaymentReview = async (form) => {
  await safeRun(async () => {
    const payload = financePaymentFormPayload(form);
    await api(`/orders/${state.activeDetail.id}/payment-snapshots`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
    await refresh();
  });
};

const saveDeliveryAssignment = async (form) => {
  if (!state.activeDetail) return;
  await safeRun(async () => {
    await api(`/deliveries/${state.activeDetail.id}/assign-provider`, {
      method: "POST",
      body: JSON.stringify(deliveryAssignmentFormPayload(form)),
    });
    await refresh();
  });
};

const saveDeliveryHandover = async (form) => {
  if (!state.activeDetail) return;
  await safeRun(async () => {
    await api(`/deliveries/${state.activeDetail.id}/handover`, {
      method: "POST",
      body: JSON.stringify(deliveryHandoverFormPayload(form)),
    });
    await refresh();
  });
};

const saveDeliveryUpdate = async (form, submitterValue) => {
  if (!state.activeDetail) return;
  await safeRun(async () => {
    await api(`/deliveries/${state.activeDetail.id}/status-updates`, {
      method: "POST",
      body: JSON.stringify(deliveryUpdateFormPayload(form, submitterValue)),
    });
    await refresh();
  });
};

const uploadProviderContract = async () => {
  if (!state.activeProviderCode || state.activeProviderCode === "__new__") {
    state.error = "Save the provider draft before attaching contract metadata.";
    render();
    return;
  }
  if (!state.providerContractUpload?.fileName) {
    return;
  }
  state.providerContractUpload.status = "uploading";
  state.providerContractUpload.error = "";
  render();
  try {
    const formData = new FormData();
    if (state.providerContractUpload.file) {
      formData.append("document_file", state.providerContractUpload.file, state.providerContractUpload.fileName);
    }
    formData.append("note", state.providerContractUpload.note || "");
    state.activeProviderDetail = await api(`/settings/providers/${state.activeProviderCode}/contracts/upload`, {
      method: "POST",
      body: formData,
    });
    state.settingsProviders = await api("/settings/providers");
    state.providerContractUpload.contractId = state.activeProviderDetail?.contracts?.[0]?.id || null;
    state.providerContractUpload.status = "uploaded";
    state.providerContractUpload.file = null;
    state.providerContractUpload.error = "";
  } catch (error) {
    state.providerContractUpload.status = "failed";
    state.providerContractUpload.error = error.message || "Contract upload failed.";
    state.error = state.providerContractUpload.error;
  } finally {
    render();
  }
};

const removeProviderContract = async (contractId) => {
  if (!state.activeProviderCode || state.activeProviderCode === "__new__") return;
  await safeRun(async () => {
    state.activeProviderDetail = await api(`/settings/providers/${state.activeProviderCode}/contracts/${contractId}`, {
      method: "DELETE",
    });
    state.settingsProviders = await api("/settings/providers");
  }, { showBusy: false });
  render();
};

const renderPackingSlipErrorDocument = (message) => `
  <!doctype html>
  <html lang="en">
    <head>
      <meta charset="utf-8" />
      <title>Cart Titan Packing Slip Error</title>
      <style>
        body {
          margin: 0;
          min-height: 100vh;
          display: grid;
          place-items: center;
          padding: 24px;
          background: #f5f2eb;
          color: #111827;
          font-family: "Instrument Sans", "Segoe UI", sans-serif;
        }
        .card {
          width: min(560px, 100%);
          padding: 24px;
          border: 1px solid #d6d3d1;
          border-radius: 20px;
          background: #fffdf8;
          box-shadow: rgba(0, 0, 0, 0.06) 0 10px 30px;
        }
        h1 {
          margin: 0 0 10px;
          font-size: 24px;
          line-height: 1.2;
        }
        p {
          margin: 0;
          color: #57534e;
          font-size: 15px;
          line-height: 1.6;
        }
      </style>
    </head>
    <body>
      <article class="card">
        <h1>Packing slip could not be prepared</h1>
        <p>${escapeHtml(message || "Something went wrong while generating this packing slip.")}</p>
      </article>
    </body>
  </html>
`;

const openPackingSlipWindow = async (orderIds, options = {}) => {
  const uniqueIds = [...new Set(orderIds.filter(Boolean))];
  if (!uniqueIds.length) {
    state.error = "Choose at least one order to print.";
    render();
    return;
  }
  const printWindow = window.open("about:blank", "_blank");
  if (!printWindow) {
    state.error = "Allow pop-ups so Cart Titan can open the packing slip.";
    render();
    return;
  }
  printWindow.document.write("<p style=\"font-family: sans-serif; padding: 24px;\">Preparing packing slip PDF…</p>");
  printWindow.document.close();
  await safeRun(async () => {
    const response = await apiBinary("/orders/packing-slips/pdf", {
      method: "POST",
      body: JSON.stringify({
        order_operation_ids: uniqueIds,
        note: options.note || "Packing slip generated",
        record_print_batch: options.recordPrintBatch !== false,
      }),
    });
    const url = URL.createObjectURL(response.blob);
    printWindow.location.replace(url);
    window.setTimeout(() => URL.revokeObjectURL(url), 60_000);
    state.selectedOrderIds.clear();
    await refresh();
  });
  if (state.error) {
    printWindow.document.open();
    printWindow.document.write(renderPackingSlipErrorDocument(state.error));
    printWindow.document.close();
  }
};

const handlePrintOrderIds = async (orderIds, note) =>
  openPackingSlipWindow(orderIds, {
    note,
    recordPrintBatch: true,
    autoPrint: true,
  });

const postAction = async (path, body = {}) => {
  await safeRun(async () => {
    await api(path, { method: "POST", body: JSON.stringify(body) });
    state.selectedOrderIds.clear();
    await refresh();
  });
};

const handleLogin = async (formElement) => {
  const form = new FormData(formElement);
  await safeRun(async () => {
    const response = await api("/auth/login", {
      method: "POST",
      body: JSON.stringify({
        email: form.get("email"),
        password: form.get("password"),
      }),
    });
    state.user = response;
    await refresh();
  });
};

const logout = () => {
  safeRun(
    async () => {
      await api("/auth/logout", { method: "POST", allowUnauthorized: true });
      state.user = null;
      state.loading = false;
      state.error = "";
    state.activeOrderId = null;
    state.activeDetail = null;
    state.activeTimeline = [];
    state.deliveryAssignmentOptions = null;
      render();
    },
    { showBusy: false },
  );
};

const renderToast = () => (state.error ? `<div class="toast toast-enter">${state.error}</div>` : "");

const renderLogin = () => `
  <main class="auth-shell">
    ${renderToast()}
    <section class="auth-card page-enter">
      <div class="brand-mark">B</div>
      <p class="eyebrow">BuyBetter operations</p>
      <h1>Run order work from one clean queue.</h1>
      <p class="muted">Sign in to print packing slips, move orders through QC, manage dispatch, and handle finance-sensitive exceptions.</p>
      <form class="login-form" data-login-form>
        <label>Email <input name="email" type="email" autocomplete="email" required placeholder="name@buybetter.ng" /></label>
        <label>Password <input name="password" type="password" autocomplete="current-password" required placeholder="••••••••" /></label>
        <button class="dub-button dub-button-primary" type="submit">${state.loading ? "Signing in..." : "Sign in"}</button>
      </form>
    </section>
  </main>
`;

const renderSidebar = () => `
  <aside class="dub-sidebar">
      <div class="dub-brand">
        <div class="dub-brand-mark">B</div>
        <div>
          <p class="dub-kicker">BuyBetter</p>
          <h1 class="dub-brand-title">Ops Console</h1>
        </div>
      </div>
      <nav class="dub-sidebar-nav">
        ${visibleNavItems()
          .map(
            (item) => `
              <button class="dub-sidebar-item ${state.page === item.key ? "is-active" : ""}" data-page="${item.key}">
                <span>${item.label}</span>
              </button>
            `,
          )
          .join("")}
      </nav>
      <div class="dub-side-card">
        <div class="dub-side-card-top">
          <span class="dub-feature-pill dub-pill-green">Daily pulse</span>
          <span class="dub-mono">${new Date().toLocaleDateString("en-GB", { day: "2-digit", month: "short" })}</span>
        </div>
        <p class="dub-side-stat">${state.overview?.ready_to_pack ?? 0}</p>
        <p class="dub-side-copy">Orders currently waiting to enter the pack-ready lane across the live operation.</p>
      </div>
      <div class="sidebar-user dub-sidebar-user">
        <div>
          <strong>${state.user?.name || "Operator"}</strong>
          <span>${state.user?.role_codes?.map(titleCase).join(", ") || "Signed in"}</span>
        </div>
        <div class="account-menu-shell">
          <button class="icon-btn" data-account-menu-toggle aria-label="Open account menu">⋯</button>
          ${
            state.accountMenuOpen
              ? `<div class="account-menu">
                  ${canManageSettings() ? `<button class="account-menu-item" data-account-action="settings">Settings</button>` : ""}
                  ${can("view_cart_titan_diagnostics") ? `<button class="account-menu-item" data-account-action="diagnostics">Diagnostics</button>` : ""}
                  <button class="account-menu-item" data-account-action="logout">Logout</button>
                </div>`
              : ""
          }
        </div>
      </div>
  </aside>
`;

const renderShellFrame = () => `
  <main class="dub-page">
    <div class="dub-grid-bg" aria-hidden="true"></div>
    <div class="dub-shell">
      <div class="js-sidebar-slot"></div>
      <section class="dub-content workspace-column js-content-slot"></section>
    </div>
    <button class="drawer-backdrop" data-close-overlay aria-label="Close panel"></button>
    <div class="js-drawer-slot"></div>
  </main>
`;

const renderTopHero = ({ chips = [], title, copy, actions = "", titleClass = "" }) => `
  <header class="dub-topbar">
    <div>
      <div class="dub-pill-row">
        ${chips.map((chip) => `<span class="dub-feature-pill ${chip.tone || ""}">${chip.label}</span>`).join("")}
      </div>
      <h2 class="dub-display ${titleClass}">${title}</h2>
      <p class="dub-lead">${copy}</p>
    </div>
    <div class="dub-actions">${actions}</div>
  </header>
`;

const renderOverviewMetrics = () => {
  const cards = [
    {
      label: "Ready to pack",
      value: state.overview?.ready_to_pack ?? 0,
      note: "Orders cleared for packing work.",
      accent: "+live",
    },
    {
      label: "Picked",
      value: state.overview?.picked ?? 0,
      note: "Packed orders still pending quality review.",
      accent: "watch",
    },
    {
      label: "Ready dispatch",
      value: state.overview?.ready ?? 0,
      note: "Dispatch-ready orders waiting for provider handling.",
      accent: "lane",
    },
    {
      label: "Needs attention",
      value: state.overview?.needs_attention ?? 0,
      note: "Exceptions and issues needing active intervention.",
      accent: "urgent",
    },
  ];

  return `
    <section class="dub-metrics">
      ${cards
        .map(
          (card, index) => `
            <article class="dub-card stagger-${index + 1}">
              <p class="dub-card-label">${card.label}</p>
              <div class="dub-metric-row">
                <strong class="dub-metric">${card.value}</strong>
                <span class="dub-delta ${index === 0 || index === 1 ? "is-up" : index === 2 ? "is-down" : "is-neutral"}">${card.accent}</span>
              </div>
              <p class="dub-card-note">${card.note}</p>
            </article>
          `,
        )
        .join("")}
    </section>
  `;
};

const renderOverviewScorecard = () => {
  const orderRows = state.orderQueue?.items || [];
  return `
    <article class="dub-card dub-card-large stagger-2">
      <div class="dub-card-head">
        <div>
          <p class="dub-card-label">Lane performance</p>
          <h3 class="dub-heading-sm">Operational scorecard</h3>
        </div>
        <button class="dub-button dub-button-outline" data-page="orders">Open live queue</button>
      </div>
      <div class="dub-table-wrap">
      <table class="dub-table">
        <thead>
          <tr>
            <th>Lane</th>
            <th>Orders</th>
            <th>Payment</th>
            <th>Status</th>
          </tr>
        </thead>
        <tbody>
          ${
            orderRows.length
              ? orderRows
                  .slice(0, 5)
                  .map(
                    (row) => `
                      <tr>
                        <td><strong>${row.customer_name}</strong><span>${row.external_order_ref}</span></td>
                        <td>${row.item_count}</td>
                        <td>${titleCase(row.payment_state)}</td>
                        <td><span class="status-chip">${titleCase(row.current_status)}</span></td>
                      </tr>
                    `,
                  )
                  .join("")
              : `<tr><td colspan="4" class="empty-table">No live queue rows yet.</td></tr>`
          }
        </tbody>
      </table>
      </div>
    </article>
  `;
};

const renderOverviewEvents = () => {
  const deliveryRows = state.deliveryQueue?.items || [];
  return `
    <article class="dub-card dub-stack-card stagger-3">
      <div class="dub-card-head">
        <div>
          <p class="dub-card-label">Live events</p>
          <h3 class="dub-heading-sm">What changed</h3>
        </div>
        <span class="dub-mono">Live feed</span>
      </div>
      <div class="dub-timeline">
        ${
          deliveryRows.length
            ? deliveryRows
                .slice(0, 5)
                .map(
                  (row, index) => `
                    <article class="dub-timeline-item">
                      <span class="dub-timeline-dot ${index % 3 === 0 ? "is-warning" : index % 3 === 1 ? "is-success" : "is-neutral"}"></span>
                      <div>
                        <p class="dub-timeline-title">${row.external_order_ref} moved through ${titleCase(row.current_status)}</p>
                        <p class="dub-timeline-meta">${row.customer_name} · ${titleCase(row.payment_state)} · ${money(row.order_total_amount)}</p>
                      </div>
                    </article>
                  `,
                )
                .join("")
            : `<div class="empty-copy">No logistics movement yet.</div>`
        }
      </div>
    </article>
  `;
};

const renderOverview = () => `
  ${renderTopHero({
    chips: [
      { label: "Same-day control", tone: "dub-pill-orange" },
      { label: "Queue-first ops", tone: "dub-pill-violet" },
      { label: "Provider scoring", tone: "dub-pill-green" },
    ],
    title: `${getGreeting()}, ${getFirstName()} 👋`,
    copy:
      "Quiet control for a noisy operation. Watch the live order lanes, spot blockers fast, and keep fulfillment work moving without turning the workspace into clutter.",
    actions: `
      <button class="dub-button dub-button-ghost" data-page="reports">Finance review</button>
      <button class="dub-button dub-button-primary" data-page="orders">Open live queue</button>
    `,
  })}
  ${renderOverviewMetrics()}
  <section class="dub-main-grid">
    ${renderOverviewScorecard()}
    ${renderOverviewEvents()}
  </section>
`;

const renderQueueRail = (queue, activeKey, attr) => `
  <aside class="queue-rail">
    ${(queue?.buckets || [])
      .map(
        (bucket) => `
          <button class="queue-pill ${activeKey === bucket.key ? "active" : ""}" ${attr}="${bucket.key}">
            <span>${bucket.label}</span>
            <strong>${bucket.count}</strong>
          </button>
        `,
      )
      .join("")}
  </aside>
`;

const renderSearch = (placeholder) => `
  <div class="search-card">
    <input data-search-input value="${state.search}" placeholder="${placeholder}" />
    <button class="dub-button dub-button-outline" data-search-submit>Search</button>
  </div>
`;

const renderPagination = (queue, mode) => {
  const total = queue?.total ?? 0;
  const limit = queue?.limit ?? (mode === "orders" ? state.orderLimit : mode === "reports" ? state.financeLimit : state.deliveryLimit);
  const offset = queue?.offset ?? 0;
  const start = total === 0 ? 0 : offset + 1;
  const end = Math.min(offset + limit, total);
  const previousDisabled = offset <= 0;
  const nextDisabled = end >= total;

  return `
    <div class="table-pagination">
      <span class="dub-mono">Rows ${start}-${end} of ${total}</span>
      <div class="table-pagination-actions">
        <button class="icon-btn table-page-btn" aria-label="Previous page" title="Previous page" data-page-dir="prev" data-page-mode="${mode}" ${previousDisabled ? "disabled" : ""}>‹</button>
        <button class="icon-btn table-page-btn" aria-label="Next page" title="Next page" data-page-dir="next" data-page-mode="${mode}" ${nextDisabled ? "disabled" : ""}>›</button>
      </div>
    </div>
  `;
};

const renderOrders = () => {
  const queue = state.orderQueue;
  const selectedCount = state.selectedOrderIds.size;
  const heroActions = [];
  if (can("order.pack.mark")) {
    heroActions.push(`<button class="dub-button dub-button-outline" data-open-quick-pick>Quick pick scan</button>`);
  }
  if (selectedCount) {
    heroActions.push(`<button class="dub-button dub-button-primary" data-print-selected>Print selected (${selectedCount})</button>`);
  }
  return `
    ${renderTopHero({
      chips: [
        { label: "Orders", tone: "dub-pill-orange" },
        { label: "Print + pack", tone: "dub-pill-violet" },
      ],
      title: "Order work, grouped into clear queues.",
      titleClass: "dub-display-wide",
      copy: "Operators should never work from one giant order dump. These lanes keep only active work visible and move resolved orders out of the way.",
      actions: heroActions.join(""),
    })}
    ${renderSearch("Search order, customer, channel, or route")}
    <section class="queue-layout">
      ${renderQueueRail(queue, state.orderBucket, "data-order-bucket")}
      ${renderTable(queue, "orders")}
    </section>
  `;
};

const renderQuickPickDrawer = () => `
  <aside class="drawer drawer-enter quick-pick-drawer">
    <div class="drawer-header">
      <div>
        <p class="eyebrow">Orders</p>
        <h2>Quick pick scan</h2>
        <p class="muted">Scan once to move a ready-to-pack order into picked without opening the full order drawer.</p>
      </div>
      <button class="icon-btn" data-close-quick-pick>×</button>
    </div>
    <section class="detail-section detail-section-first">
      <div class="detail-callout">
        <strong>Scanner pattern</strong>
        <span>Use a scanner that types the Cart Titan order operation ID and sends Enter. This tool is visible only to roles that can mark orders as picked.</span>
      </div>
      <form class="quick-pick-form" data-quick-pick-form>
        <label>
          Order operation ID
          <input name="order_operation_id" placeholder="Paste or scan Cart Titan order UUID" autocomplete="off" autofocus />
        </label>
        <button class="dub-button dub-button-primary" type="submit">Mark picked</button>
      </form>
      ${state.quickPickFeedback ? `<p class="quick-pick-feedback">${state.quickPickFeedback}</p>` : ""}
    </section>
  </aside>
`;

const financeRailBuckets = (queue) => {
  return queue?.buckets?.length
    ? queue.buckets.map((bucket) => ({ key: bucket.key, label: bucket.label, count: bucket.count }))
    : [{ key: "finance_all", label: "All finance records", count: queue?.total ?? 0 }];
};

const financeVisibleRows = () => state.financeQueue?.items || [];

const areAllVisibleFinanceRowsSelected = () => {
  const rows = financeVisibleRows();
  return rows.length > 0 && rows.every((row) => state.selectedFinanceIds.has(row.id));
};

const renderFinanceQueueRail = (queue) => `
  <aside class="queue-rail">
    ${financeRailBuckets(queue)
      .map(
        (bucket) => `
          <button class="queue-pill ${state.financeBucket === bucket.key ? "active" : ""}" data-finance-bucket="${bucket.key}">
            <span>${bucket.label}</span>
            <strong>${bucket.count}</strong>
          </button>
        `,
      )
      .join("")}
  </aside>
`;

const renderFinanceTable = (queue) => {
  const rows = queue?.items || [];
  const activeLabel = financeRailBuckets(queue).find((bucket) => bucket.key === state.financeBucket)?.label || "All Finance Records";
  const selectedCount = rows.filter((row) => state.selectedFinanceIds.has(row.id)).length;
  if (!rows.length) {
    return `
      <section class="dub-card table-card">
        <div class="dub-card-head">
          <div>
            <p class="dub-card-label">Finance lane</p>
            <h3 class="dub-heading-sm">${activeLabel}</h3>
          </div>
          ${renderPagination(queue, "reports")}
        </div>
        <div class="empty-copy">No finance records match this slice yet.</div>
      </section>
    `;
  }

  return `
    <section class="dub-card table-card">
      <div class="dub-card-head">
          <div>
            <p class="dub-card-label">Finance lane</p>
            <h3 class="dub-heading-sm">${activeLabel}</h3>
          </div>
          ${renderPagination(queue, "reports")}
        </div>
      <div class="finance-batch-bar">
        <div class="finance-batch-copy">
          <strong>${selectedCount ? `${selectedCount} selected` : "Batch export is available on the page."}</strong>
          <span>Keep sensitive review in the drawer. Use the page only for low-risk bulk work.</span>
        </div>
        <div class="finance-batch-actions">
          <button class="dub-button dub-button-outline compact-btn" data-finance-clear-selection ${selectedCount ? "" : "disabled"}>Clear</button>
          <button class="dub-button dub-button-primary compact-btn" data-finance-export-selected ${selectedCount ? "" : "disabled"}>Export selected</button>
        </div>
      </div>
      <div class="dub-table-wrap">
      <table class="dub-table">
        <thead>
          <tr>
            <th><input type="checkbox" data-select-all-finance ${areAllVisibleFinanceRowsSelected() ? "checked" : ""} aria-label="Select visible finance rows" /></th>
            <th>Order</th>
            <th>Customer</th>
            <th>Channel</th>
            <th>Payment Status</th>
            <th>Settlement Status</th>
            <th>Last Updated</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          ${rows
            .map(
              (row) => `
                <tr class="provider-table-row" data-finance-order-id="${row.id}" tabindex="0" role="button" aria-label="Open finance detail for ${row.external_order_ref}">
                  <td><input type="checkbox" data-select-finance="${row.id}" ${state.selectedFinanceIds.has(row.id) ? "checked" : ""} aria-label="Select ${row.external_order_ref}" /></td>
                  <td><strong>${row.external_order_ref}</strong><span>${row.item_count} item(s)</span></td>
                  <td><strong>${row.customer_name}</strong></td>
                  <td>${titleCase(row.channel_code)}</td>
                  <td>${titleCase(row.verification_status || row.payment_state)}</td>
                  <td>${titleCase(row.settlement_status || "not_captured_yet")}</td>
                  <td>${new Date(row.latest_operational_event_at).toLocaleString("en-NG")}</td>
                  <td><button class="dub-button dub-button-outline compact-btn" data-open-order="${row.id}">Open</button></td>
                </tr>
              `,
            )
            .join("")}
        </tbody>
      </table>
      </div>
    </section>
  `;
};

const renderFinanceReview = () => {
  const queue = state.financeQueue;
  const selectedCount = state.selectedFinanceIds.size;
  return `
    ${renderTopHero({
      chips: [
        { label: "Finance review", tone: "dub-pill-green" },
        { label: "Cross-order finance index", tone: "dub-pill-violet" },
      ],
      title: "Finance-sensitive review across all orders.",
      titleClass: "dub-display-wide",
      copy:
        "Use one restricted workspace to scan finance-relevant orders, then open the shared order drawer for payment evidence, settlement posture, refund context, and notes.",
      actions: selectedCount ? `<button class="dub-button dub-button-outline" data-finance-export-selected>Export selected (${selectedCount})</button>` : "",
    })}
    ${renderSearch("Search order, customer, or payment reference")}
    <section class="queue-layout">
      ${renderFinanceQueueRail(queue)}
      ${renderFinanceTable(queue)}
    </section>
  `;
};

const renderDeliveries = () => {
  const queue = state.deliveryQueue;
  return `
    ${renderTopHero({
      chips: [
        { label: "Logistics", tone: "dub-pill-green" },
        { label: "Dispatch control", tone: "dub-pill-violet" },
      ],
      title: "Provider assignment and handover in one lane.",
      titleClass: "dub-display-wide",
      copy: "Track dispatch-ready work, assign providers, and record delivery movement without mixing it into packing or QC work.",
    })}
    ${renderSearch("Search delivery, customer, route, or channel")}
    <section class="queue-layout">
      ${renderQueueRail(queue, state.deliveryBucket, "data-delivery-bucket")}
      ${renderTable(queue, "deliveries")}
    </section>
  `;
};

const renderStaticPage = (title, copy, options = {}) => {
  const chip = options.restricted ? { label: "Restricted lane", tone: "dub-pill-violet" } : { label: "Finance lane", tone: "dub-pill-green" };
  const bodyTitle = options.restricted ? `${title} is restricted.` : `${title} is reserved.`;
  const bodyCopy = options.restricted
    ? "This lane is only available to finance-authorized users."
    : "This slot is intentionally held so the product shape stays stable while the deeper workflow is connected.";

  return `
    ${renderTopHero({
      chips: [chip],
      title,
      titleClass: "dub-display-wide",
      copy,
    })}
    <section class="dub-card empty-surface">
      <strong>${bodyTitle}</strong>
      <p>${bodyCopy}</p>
    </section>
  `;
};

const renderSettingsSectionRail = () => {
  const sections = [
    { key: "providers", label: "Delivery partners", count: state.settingsProviders?.items?.length ?? 0 },
    { key: "deliveryRules", label: "Delivery rules", count: state.settingsDeliveryRules?.items?.length ?? 0 },
    { key: "fallbackRules", label: "Fallback rules", count: state.settingsFallbackRules?.items?.length ?? 0 },
    { key: "sameDayPolicies", label: "Same-day policy", count: state.settingsSameDayPolicies?.items?.length ?? 0 },
    { key: "integrations", label: "Integrations", count: state.settingsIntegrations?.items?.length ?? 0 },
  ];

  return `
    <aside class="queue-rail">
      ${sections
        .map(
          (section) => `
            <button class="queue-pill ${state.settingsSection === section.key ? "active" : ""}" data-settings-section="${section.key}">
              <span>${section.label}</span>
              <strong>${section.count}</strong>
            </button>
          `,
        )
        .join("")}
    </aside>
  `;
};

const providerMissingFieldLabels = {
  contact_name: "contact name",
  office_address: "office address",
  contact_channel: "contact email or phone",
  contact_email: "contact email",
  contact_phone: "contact phone",
  provider_name: "provider name",
  provider_mode: "provider mode",
  fulfillment_method_codes: "fulfillment methods",
  coverage_codes: "coverage zones",
  service_codes: "service tags",
};

const formatMissingField = (field) => providerMissingFieldLabels[field] || titleCase(field).toLowerCase();

const formatListLabel = (values, fallback) => (values?.length ? values.map(titleCase).join(" · ") : fallback);

const getProviderRows = () => {
  const query = currentSettingsSearch().trim().toLowerCase();
  const rows = state.settingsProviders?.items || [];
  const filtered = query
    ? rows.filter((row) =>
        [row.provider_name, row.provider_code, ...(row.service_codes || []), ...(row.coverage_codes || []), ...(row.fulfillment_method_codes || [])]
          .join(" ")
          .toLowerCase()
          .includes(query),
      )
    : rows;
  const start = currentSettingsOffset();
  const end = start + state.settingsLimit;
  return {
    total: filtered.length,
    offset: start,
    limit: state.settingsLimit,
    items: filtered.slice(start, end),
  };
};

const renderSettingsPagination = (queue, attr = "data-settings-page-dir") => {
  const total = queue.total;
  const start = total === 0 ? 0 : queue.offset + 1;
  const end = Math.min(queue.offset + queue.limit, total);
  const previousDisabled = queue.offset <= 0;
  const nextDisabled = end >= total;

  return `
    <div class="table-pagination">
      <span class="dub-mono">Rows ${start}-${end} of ${total}</span>
      <div class="table-pagination-actions">
        <button class="icon-btn table-page-btn" aria-label="Previous page" title="Previous page" ${attr}="prev" ${previousDisabled ? "disabled" : ""}>‹</button>
        <button class="icon-btn table-page-btn" aria-label="Next page" title="Next page" ${attr}="next" ${nextDisabled ? "disabled" : ""}>›</button>
      </div>
    </div>
  `;
};

const renderProviderDirectory = () => {
  const queue = getProviderRows();
  return `
    <section class="settings-directory">
      <div class="search-card settings-search">
        <input data-settings-search-input value="${currentSettingsSearch()}" placeholder="Search provider, code, service, or fulfillment method" />
        <button class="dub-button dub-button-outline" data-settings-search-submit>Search</button>
      </div>
      <section class="dub-card table-card">
        <div class="dub-card-head">
          <div>
            <p class="dub-card-label">Delivery partners</p>
            <h3 class="dub-heading-sm">Provider directory</h3>
          </div>
          <div class="settings-directory-actions">
            <button class="dub-button dub-button-primary" data-settings-new>New</button>
          </div>
        </div>
        ${
          queue.items.length
            ? `
              <div class="dub-table-wrap">
                <table class="dub-table provider-table">
                  <thead>
                    <tr>
                      <th>Provider</th>
                      <th>Services</th>
                      <th>Fulfillment</th>
                      <th>Approval</th>
                      <th>Readiness</th>
                    </tr>
                  </thead>
                  <tbody>
                    ${queue.items
                      .map(
                        (row) => `
                          <tr class="provider-table-row" data-provider-code="${row.provider_code}" tabindex="0" role="button" aria-label="Open ${row.provider_name}">
                            <td>
                              <strong>${row.provider_name}</strong>
                              <span>${titleCase(row.provider_code)}</span>
                            </td>
                            <td>${formatListLabel(row.service_codes, "No service tags yet")}</td>
                            <td>${formatListLabel(row.fulfillment_method_codes, "No fulfillment methods yet")}</td>
                            <td><span class="status-chip">${titleCase(row.approval_status)}</span></td>
                            <td>
                              <strong>${row.is_assignable ? "Ready" : `${row.missing_field_count} gaps`}</strong>
                              <span>${row.missing_fields?.length ? row.missing_fields.map(formatMissingField).join(", ") : "No required fields missing"}</span>
                            </td>
                          </tr>
                        `,
                      )
                      .join("")}
                  </tbody>
                </table>
              </div>
              <div class="settings-table-footer">
                ${renderSettingsPagination(queue, "data-settings-page-dir")}
              </div>
            `
            : `
              <div class="empty-copy">
                ${currentSettingsSearch() ? "No providers match this search yet." : "No providers have been added yet."}
              </div>
              <div class="settings-table-footer">
                ${renderSettingsPagination(queue, "data-settings-page-dir")}
              </div>
            `
        }
      </section>
    </section>
  `;
};

const getSettingsRows = (items, matcher) => {
  const query = currentSettingsSearch().trim().toLowerCase();
  const filtered = query ? items.filter((item) => matcher(item).toLowerCase().includes(query)) : items;
  const start = currentSettingsOffset();
  const end = start + state.settingsLimit;
  return { total: filtered.length, offset: start, limit: state.settingsLimit, items: filtered.slice(start, end) };
};

const renderSettingsDirectoryCard = ({ label, title, searchPlaceholder, newLabel = "New", showNewButton = true, queue, columns, rowsHtml, emptyCopy }) => `
  <section class="settings-directory">
    <div class="search-card settings-search">
      <input data-settings-search-input value="${currentSettingsSearch()}" placeholder="${searchPlaceholder}" />
      <button class="dub-button dub-button-outline" data-settings-search-submit>Search</button>
    </div>
    <section class="dub-card table-card">
      <div class="dub-card-head">
        <div>
          <p class="dub-card-label">${label}</p>
          <h3 class="dub-heading-sm">${title}</h3>
        </div>
        ${showNewButton ? `<div class="settings-directory-actions"><button class="dub-button dub-button-primary" data-settings-new>${newLabel}</button></div>` : ""}
      </div>
      ${
        queue.items.length
          ? `
            <div class="dub-table-wrap">
              <table class="dub-table provider-table">
                <thead>
                  <tr>${columns.map((column) => `<th>${column}</th>`).join("")}</tr>
                </thead>
                <tbody>${rowsHtml}</tbody>
              </table>
            </div>
            <div class="settings-table-footer">${renderSettingsPagination(queue, "data-settings-page-dir")}</div>
          `
          : `
            <div class="empty-copy">${emptyCopy}</div>
            <div class="settings-table-footer">${renderSettingsPagination(queue, "data-settings-page-dir")}</div>
          `
      }
    </section>
  </section>
`;

const renderDeliveryRulesDirectory = () => {
  const rows = state.settingsDeliveryRules?.items || [];
  const queue = getSettingsRows(rows, (row) =>
    [
      row.delivery_area_label,
      row.delivery_area_code,
      row.area_group,
      row.fulfillment_method_code,
      row.service_level_code,
      row.customer_charge_amount,
      row.state_code,
    ].join(" "),
  );
  return renderSettingsDirectoryCard({
    label: "Delivery rules",
    title: "Live area, allowance, and charge rules",
    searchPlaceholder: "Search area, service level, group, store, or charge",
    showNewButton: false,
    queue,
    columns: ["Area", "Option", "Charge", "Allowed", "History"],
    rowsHtml: queue.items
      .map(
        (row) => `
          <tr class="provider-table-row" data-settings-row-id="${row.id}" tabindex="0" role="button" aria-label="Open ${row.delivery_area_label}">
            <td><strong>${row.delivery_area_label}</strong><span>${row.delivery_area_code} · ${row.store_code.toUpperCase()}</span></td>
            <td>${row.service_level_code ? titleCase(row.service_level_code) : titleCase(row.fulfillment_method_code)}</td>
            <td>${money(row.customer_charge_amount)}</td>
            <td><span class="status-chip">${row.is_allowed ? "Allowed" : "Blocked"}</span></td>
            <td>${row.price_history_count} version${Number(row.price_history_count) === 1 ? "" : "s"}</td>
          </tr>
        `,
      )
      .join(""),
    emptyCopy: currentSettingsSearch() ? "No delivery rules match this search yet." : "No delivery rules have been loaded yet.",
  });
};

const renderFallbackRulesDirectory = () => {
  const rows = state.settingsFallbackRules?.items || [];
  const queue = getSettingsRows(rows, (row) =>
    [row.state_code, row.service_level_code, row.fulfillment_method_code, row.customer_charge_amount, row.store_code].join(" "),
  );
  return renderSettingsDirectoryCard({
    label: "Fallback rules",
    title: "Unresolved-area delivery fallback charges",
    searchPlaceholder: "Search state, service level, store, or charge",
    showNewButton: false,
    queue,
    columns: ["State", "Option", "Charge", "Guard", "History"],
    rowsHtml: queue.items
      .map(
        (row) => `
          <tr class="provider-table-row" data-settings-row-id="${row.id}" tabindex="0" role="button" aria-label="Open ${row.state_code} ${row.service_level_code}">
            <td><strong>${row.state_code}</strong><span>${row.store_code.toUpperCase()}</span></td>
            <td>${titleCase(row.service_level_code)}</td>
            <td>${money(row.customer_charge_amount)}</td>
            <td><span class="status-chip">${row.requires_unresolved_area ? "Unresolved only" : "Unsafe"}</span></td>
            <td>${row.history_count} version${Number(row.history_count) === 1 ? "" : "s"}</td>
          </tr>
        `,
      )
      .join(""),
    emptyCopy: currentSettingsSearch() ? "No fallback rules match this search yet." : "No fallback rules have been loaded yet.",
  });
};

const weekdayLabel = (day) =>
  (
    {
      1: "Mon",
      2: "Tue",
      3: "Wed",
      4: "Thu",
      5: "Fri",
      6: "Sat",
      7: "Sun",
    }[Number(day)] || String(day)
  );

const renderSameDayPoliciesDirectory = () => {
  const rows = state.settingsSameDayPolicies?.items || [];
  const queue = getSettingsRows(rows, (row) =>
    [row.store_code, row.service_level_code, row.cutoff_time_local, row.timezone_name, ...(row.weekday_numbers || [])].join(" "),
  );
  return renderSettingsDirectoryCard({
    label: "Same-day policy",
    title: "Shared same-day cutoff and weekday rules",
    searchPlaceholder: "Search store, cutoff, timezone, or weekday",
    showNewButton: false,
    queue,
    columns: ["Store", "Service", "Cutoff", "Weekdays", "History"],
    rowsHtml: queue.items
      .map(
        (row) => `
          <tr class="provider-table-row" data-settings-row-id="${row.id}" tabindex="0" role="button" aria-label="Open ${row.store_code} same-day policy">
            <td><strong>${row.store_code.toUpperCase()}</strong><span>${row.timezone_name}</span></td>
            <td>${titleCase(row.service_level_code)}</td>
            <td>${row.cutoff_time_local}</td>
            <td>${(row.weekday_numbers || []).map(weekdayLabel).join(" · ")}</td>
            <td>${row.history_count} version${Number(row.history_count) === 1 ? "" : "s"}</td>
          </tr>
        `,
      )
      .join(""),
    emptyCopy: currentSettingsSearch() ? "No same-day policies match this search yet." : "No same-day policies have been loaded yet.",
  });
};

const renderIntegrationsDirectory = () => {
  const rows = state.settingsIntegrations?.items || [];
  const queue = getSettingsRows(rows, (row) =>
    [row.connection_name, row.connection_code, row.purpose_label, row.status_code, row.store_code].join(" "),
  );
  return renderSettingsDirectoryCard({
    label: "Integrations",
    title: "Channel and middleware connections",
    searchPlaceholder: "Search connection, purpose, store, or status",
    queue,
    columns: ["Connection", "Store", "Purpose", "Status", "Last checked"],
    rowsHtml: queue.items
      .map(
        (row) => `
          <tr class="provider-table-row" data-settings-row-id="${row.id}" tabindex="0" role="button" aria-label="Open ${row.connection_name}">
            <td><strong>${row.connection_name}</strong><span>${row.connection_code}</span></td>
            <td>${row.store_code.toUpperCase()}</td>
            <td>${row.purpose_label}</td>
            <td><span class="status-chip">${titleCase(row.status_code)}</span></td>
            <td>${row.last_checked_at ? new Date(row.last_checked_at).toLocaleString("en-NG") : "Not checked yet"}</td>
          </tr>
        `,
      )
      .join(""),
    emptyCopy: currentSettingsSearch() ? "No integrations match this search yet." : "No integrations have been added yet.",
  });
};

const providerOptionLabel = (options, value, fallback = "Not set") =>
  options?.find((option) => option.value === value)?.label || (value ? titleCase(value) : fallback);

const renderSelectOptions = (options, selectedValue, placeholder) => `
  ${placeholder ? `<option value="">${placeholder}</option>` : ""}
  ${(options || [])
    .map((option) => `<option value="${option.value}" ${option.value === selectedValue ? "selected" : ""}>${option.label}</option>`)
    .join("")}
`;

const renderCheckboxGroup = (name, options, selectedValues, helperText) => `
  <div class="settings-check-group-shell">
    <div class="settings-check-group">
      ${(options || [])
        .map(
          (option) => `
            <label class="settings-check-option">
              <input type="checkbox" name="${name}" value="${option.value}" ${(selectedValues || []).includes(option.value) ? "checked" : ""} />
              <span>${option.label}</span>
            </label>
          `,
        )
        .join("")}
    </div>
    ${helperText ? `<p class="settings-helper-copy">${helperText}</p>` : ""}
  </div>
`;

const renderProviderFieldValue = (value, fallback) => {
  const hasValue = Boolean(value && String(value).trim());
  return `<div class="settings-provider-value ${hasValue ? "" : "is-empty"}">${hasValue ? value : fallback}</div>`;
};

const renderProviderDetail = () => {
  const providerMeta = state.settingsProviderMeta || {
    provider_mode_options: [],
    service_code_options: [],
    coverage_code_options: [],
    fulfillment_method_options: [],
    integration_mode_options: [],
    default_cost_policy_options: [],
  };
  const provider =
    state.activeProviderCode === "__new__"
      ? {
          provider_code: "",
          provider_name: "",
          provider_mode: "manual_update",
          service_codes: [],
          coverage_codes: [],
          fulfillment_method_codes: [],
          contact_name: "",
          contact_email: "",
          contact_phone: "",
          office_address: "",
          pickup_integration_mode: "none",
          delivery_integration_mode: "none",
          default_cost_policy: "",
          notes: "",
          contracts: [],
          approval_status: "draft",
          missing_fields: [],
          integration: { pickup: { mode: "none", configured: false }, delivery: { mode: "none", configured: false }, integration_enabled: false, status_note: "" },
          supports_api: false,
          requires_manual_update: false,
        }
      : state.activeProviderDetail;

  if (!provider) {
    return "";
  }

  const isNew = state.activeProviderMode === "new";
  const isEditing = state.activeProviderMode === "edit" || isNew;
  const canEditDraft = !isNew && provider.approval_status === "draft";
  const contactLine = [provider.contact_name, provider.contact_email, provider.contact_phone].filter(Boolean).join(" · ") || "No contact details yet.";
  const systemStatusSummary = [
    provider.supports_api ? "Supports API" : "No API lane yet",
    provider.requires_manual_update ? "Needs manual follow-up" : "No manual follow-up required",
    provider.integration?.pickup?.configured ? "Pickup configured" : "Pickup not configured",
    provider.integration?.delivery?.configured ? "Delivery configured" : "Delivery not configured",
    provider.integration?.integration_enabled ? "Integration enabled" : "Integration disabled",
  ].join(" · ");
  const integrationSummary = [
    `Pickup: ${providerOptionLabel(providerMeta.integration_mode_options, provider.integration?.pickup?.mode || provider.pickup_integration_mode || "none", "None")}`,
    `Delivery: ${providerOptionLabel(providerMeta.integration_mode_options, provider.integration?.delivery?.mode || provider.delivery_integration_mode || "none", "None")}`,
    provider.integration?.integration_enabled ? "Integration enabled" : "Integration disabled",
  ].join(" · ");
  return `
    <aside class="drawer drawer-enter settings-drawer">
      <div class="dub-card-head">
        <div>
          <p class="dub-card-label">${isNew ? "New draft" : provider.provider_code}</p>
          <h3 class="dub-heading-sm">${provider.provider_name || "Create provider draft"}</h3>
        </div>
        <div class="settings-detail-actions">
          <button class="icon-btn" data-close-provider-drawer>×</button>
          <span class="status-chip">${titleCase(provider.approval_status || "draft")}</span>
          ${canEditDraft && !isEditing ? `<button class="dub-button dub-button-outline compact-btn" data-provider-edit>Edit</button>` : ""}
          ${canEditDraft && isEditing ? `<button class="dub-button dub-button-outline compact-btn" data-provider-cancel-edit>Cancel edit</button>` : ""}
          ${isEditing ? `<button class="dub-button dub-button-primary compact-btn" type="submit" form="provider-settings-form">${isNew ? "Create draft" : "Save changes"}</button>` : ""}
          ${!isNew && !isEditing && provider.approval_status === "draft" ? `<button class="dub-button dub-button-outline compact-btn" data-provider-submit-approval="${provider.provider_code}">Submit</button>` : ""}
          ${!isNew && provider.approval_status === "pending_approval" ? `<button class="dub-button dub-button-primary compact-btn" data-provider-approve="${provider.provider_code}">Approve</button>` : ""}
          ${!isNew && provider.approval_status === "pending_approval" ? `<button class="dub-button dub-button-outline compact-btn" data-provider-reject="${provider.provider_code}">Reject</button>` : ""}
        </div>
      </div>
      <div class="settings-pills">
        <span class="dub-feature-pill dub-pill-green">${provider.is_assignable ? "Assignable" : "Not assignable"}</span>
        <span class="dub-feature-pill">${formatListLabel(provider.fulfillment_method_codes, "No fulfillment methods")}</span>
        <span class="dub-feature-pill">${formatListLabel(provider.coverage_codes, "No coverage")}</span>
      </div>
      <div class="missing-fields-copy">${provider.missing_fields?.length ? `Missing: ${provider.missing_fields.map(formatMissingField).join(", ")}` : "No required fields are missing."}</div>
      ${
        isEditing
          ? `
            <form class="settings-form" id="provider-settings-form" data-provider-form>
              <div class="settings-form-grid">
                ${
                  isNew
                    ? `<div class="settings-provider-field">
                        <span class="settings-provider-label">Provider code</span>
                        <strong>Generated when you save the draft</strong>
                      </div>`
                    : `<label>Provider code<input name="provider_code" value="${provider.provider_code || ""}" readonly /></label>`
                }
                <label>Provider name<input name="provider_name" value="${provider.provider_name || ""}" required /></label>
                <label>Provider mode<select name="provider_mode" required>${renderSelectOptions(providerMeta.provider_mode_options, provider.provider_mode || "manual_update")}</select></label>
                <label>Contact name<input name="contact_name" value="${provider.contact_name || ""}" /></label>
                <label>Contact email<input type="email" name="contact_email" value="${provider.contact_email || ""}" placeholder="ops@provider.ng" /></label>
                <label>Contact phone<input type="tel" name="contact_phone" value="${provider.contact_phone || ""}" placeholder="+234..." /></label>
                <label>Default cost policy<select name="default_cost_policy">${renderSelectOptions(providerMeta.default_cost_policy_options, provider.default_cost_policy || "", "Select a default cost rule")}</select></label>
                <label>Pickup integration mode<select name="pickup_integration_mode">${renderSelectOptions(providerMeta.integration_mode_options, provider.integration?.pickup?.mode || provider.pickup_integration_mode || "none")}</select></label>
                <label>Delivery integration mode<select name="delivery_integration_mode">${renderSelectOptions(providerMeta.integration_mode_options, provider.integration?.delivery?.mode || provider.delivery_integration_mode || "none")}</select></label>
                <label class="settings-form-span">Services${renderCheckboxGroup("service_codes", providerMeta.service_code_options, provider.service_codes, "Choose the service lanes this provider can handle.")}</label>
                <label class="settings-form-span">Coverage zones${renderCheckboxGroup("coverage_codes", providerMeta.coverage_code_options, provider.coverage_codes, "Choose the places this provider can realistically cover.")}</label>
                <label class="settings-form-span">Fulfillment methods${renderCheckboxGroup("fulfillment_method_codes", providerMeta.fulfillment_method_options, provider.fulfillment_method_codes, "Choose whether this partner handles delivery, pickup handover, or both.")}</label>
                <label class="settings-form-span">Office address<textarea name="office_address" rows="3">${provider.office_address || ""}</textarea></label>
                <label class="settings-form-span">Notes<textarea name="notes" rows="3">${provider.notes || ""}</textarea></label>
              </div>
            </form>
          `
          : `
            <section class="settings-provider-summary">
              <div class="settings-provider-grid">
                <div class="settings-provider-field"><span class="settings-provider-label">Provider mode</span>${renderProviderFieldValue(providerOptionLabel(providerMeta.provider_mode_options, provider.provider_mode || "manual_update"), "Not set")}</div>
                <div class="settings-provider-field"><span class="settings-provider-label">Default cost policy</span>${renderProviderFieldValue(providerOptionLabel(providerMeta.default_cost_policy_options, provider.default_cost_policy, ""), "Not set yet.")}</div>
                <div class="settings-provider-field"><span class="settings-provider-label">Contact</span>${renderProviderFieldValue([provider.contact_name, provider.contact_email, provider.contact_phone].filter(Boolean).join(" · "), "No contact details yet.")}</div>
                <div class="settings-provider-field"><span class="settings-provider-label">API capability</span>${renderProviderFieldValue(provider.supports_api ? "Supports API" : "", "Manual / sheet flow")}</div>
                <div class="settings-provider-field settings-provider-field-span"><span class="settings-provider-label">Integration status</span>${renderProviderFieldValue(integrationSummary, "No integration status yet.")}</div>
                <div class="settings-provider-field settings-provider-field-span"><span class="settings-provider-label">System status</span>${renderProviderFieldValue(systemStatusSummary, "No system status yet.")}</div>
                <div class="settings-provider-field settings-provider-field-span"><span class="settings-provider-label">Office address</span>${renderProviderFieldValue(provider.office_address, "No office address yet.")}</div>
                <div class="settings-provider-field settings-provider-field-span"><span class="settings-provider-label">Notes</span>${renderProviderFieldValue(provider.notes, "No internal notes yet.")}</div>
              </div>
            </section>
          `
      }
      ${
        !isNew
          ? `
            <section class="settings-subsection">
              <div class="dub-card-head">
                <div>
                  <p class="dub-card-label">Contract metadata</p>
                  <h3 class="dub-heading-sm">Documents</h3>
                </div>
              </div>
              <div class="settings-contract-list">
                ${
                  provider.contracts?.length
                    ? provider.contracts
                        .map(
                          (contract) => `
                            <div class="contract-row">
                              <div class="contract-row-copy">
                                <span class="contract-row-title">${contract.file_name || contract.storage_key || "No file name"}</span>
                                <span class="contract-row-meta">${titleCase(contract.document_type)}${contract.uploaded_at ? ` · ${new Date(contract.uploaded_at).toLocaleString("en-NG")}` : ""}</span>
                              </div>
                              ${
                                isEditing
                                  ? `<button class="dub-button dub-button-outline" type="button" data-provider-contract-remove="${contract.id}">Remove</button>`
                                  : ""
                              }
                            </div>
                          `,
                        )
                        .join("")
                    : ``
                }
              </div>
              ${
                isEditing
                  ? `
                    <div class="settings-form settings-contract-form">
                      <div class="settings-form-grid">
                        <label class="settings-form-span settings-upload-field">
                          <span>Contract file</span>
                          <span class="settings-upload-box">
                            <span class="settings-upload-title">Choose a PDF or image</span>
                            <span class="settings-upload-copy">Drag a signed contract here or browse from your device.</span>
                            <input type="file" name="document_file" accept=".pdf,image/*" data-provider-contract-input />
                          </span>
                        </label>
                        <label class="settings-form-span">Note<textarea name="note" rows="2" data-provider-contract-note>${state.providerContractUpload?.note || ""}</textarea></label>
                      </div>
                      <div class="settings-upload-status${state.providerContractUpload?.status === "idle" && !state.providerContractUpload?.fileName ? " is-hidden" : ""}">
                        <div class="settings-upload-status-copy">
                          <span class="settings-upload-status-title">${
                            state.providerContractUpload?.fileName || "No file selected"
                          }</span>
                          <span class="settings-upload-status-meta">${
                            state.providerContractUpload?.status === "uploading"
                              ? "Uploading now..."
                              : state.providerContractUpload?.status === "uploaded"
                                ? "Attached to this provider."
                                : state.providerContractUpload?.status === "failed"
                                  ? state.providerContractUpload?.error || "Upload failed."
                                  : "Ready to upload."
                          }</span>
                        </div>
                        <div class="settings-upload-status-actions">
                          ${
                            state.providerContractUpload?.status === "failed"
                              ? `<button class="dub-button dub-button-outline" type="button" data-provider-contract-retry>Retry</button>`
                              : ""
                          }
                          ${
                            state.providerContractUpload?.status !== "uploading" && state.providerContractUpload?.fileName
                              ? `<button class="dub-button dub-button-outline" type="button" data-provider-contract-clear>Remove</button>`
                              : ""
                          }
                        </div>
                      </div>
                    </div>
                  `
                  : ""
              }
            </section>
          `
          : ""
      }
    </aside>
  `;
};

const settingsOptionLabel = (options, value, fallback = "Not set") =>
  options?.find((option) => option.value === value)?.label || (value ? titleCase(value) : fallback);

const renderApprovalActions = (detail, editAttr, cancelAttr, formId, createLabel, saveLabel, submitAttr, approveAttr, rejectAttr) => {
  const availability = detail?.availability || { can_edit: false, can_submit: false, can_approve: false };
  const isNew = state.activeSettingsRecordId === "__new__";
  const isEditing = state.activeSettingsMode === "edit" || isNew;
  return `
    <div class="settings-detail-actions">
      <button class="icon-btn" data-close-settings-drawer>×</button>
      <span class="status-chip">${titleCase(detail?.approval_status || "draft")}</span>
      ${availability.can_edit && !isEditing ? `<button class="dub-button dub-button-outline compact-btn" ${editAttr}>Edit</button>` : ""}
      ${availability.can_edit && isEditing && !isNew ? `<button class="dub-button dub-button-outline compact-btn" ${cancelAttr}>Cancel edit</button>` : ""}
      ${isEditing ? `<button class="dub-button dub-button-primary compact-btn" type="submit" form="${formId}">${isNew ? createLabel : saveLabel}</button>` : ""}
      ${!isNew && !isEditing && availability.can_submit ? `<button class="dub-button dub-button-outline compact-btn" ${submitAttr}>Submit</button>` : ""}
      ${!isNew && availability.can_approve ? `<button class="dub-button dub-button-primary compact-btn" ${approveAttr}>Approve</button>` : ""}
      ${!isNew && availability.can_approve ? `<button class="dub-button dub-button-outline compact-btn" ${rejectAttr}>Reject</button>` : ""}
    </div>
  `;
};

const renderDeliveryRuleDetail = () => {
  const meta = state.settingsDeliveryRulesMeta || {};
  const detail = state.activeSettingsDetail;
  if (!detail) return "";
  const isEditing = state.activeSettingsMode === "edit";
  return `
    <aside class="drawer drawer-enter settings-drawer">
      <div class="dub-card-head">
        <div>
          <p class="dub-card-label">${detail.store_code?.toUpperCase()} · ${detail.state_code || "State not set"}</p>
          <h3 class="dub-heading-sm">${detail.delivery_area_label || "Delivery rule"}</h3>
        </div>
        <div class="settings-detail-actions">
          <button class="icon-btn" data-close-settings-drawer>×</button>
          <span class="status-chip">${detail.is_allowed ? "Allowed" : "Blocked"}</span>
          ${!isEditing ? `<button class="dub-button dub-button-outline compact-btn" data-settings-edit>Edit</button>` : ""}
          ${isEditing ? `<button class="dub-button dub-button-outline compact-btn" data-settings-cancel-edit>Cancel edit</button>` : ""}
          ${isEditing ? `<button class="dub-button dub-button-primary compact-btn" type="submit" form="settings-delivery-rule-form">Save changes</button>` : ""}
        </div>
      </div>
      <div class="settings-pills">
        <span class="dub-feature-pill">${detail.service_level_code ? titleCase(detail.service_level_code) : titleCase(detail.fulfillment_method_code)}</span>
        <span class="dub-feature-pill">${detail.area_group ? titleCase(detail.area_group) : "No group"}</span>
        <span class="dub-feature-pill">${detail.price_history_count} version${Number(detail.price_history_count) === 1 ? "" : "s"}</span>
      </div>
      ${
        isEditing
          ? `
            <form class="settings-form" id="settings-delivery-rule-form" data-settings-form>
              <div class="settings-form-grid">
                <label>Area<input value="${detail.delivery_area_label || ""}" readonly /></label>
                <label>Area code<input value="${detail.delivery_area_code || ""}" readonly /></label>
                <label>Fulfillment type<select name="fulfillment_method_code" disabled>${renderSelectOptions(meta.fulfillment_method_options, detail.fulfillment_method_code || "delivery")}</select></label>
                <label>Option<select name="service_level_code" disabled>${renderSelectOptions(meta.service_level_options, detail.service_level_code || "", "Select option")}</select></label>
                <label>Customer charge<input name="customer_charge_amount" value="${detail.customer_charge_amount || ""}" required /></label>
                <label>Currency<select name="currency_code">${renderSelectOptions(meta.currency_options, detail.currency_code || "NGN")}</select></label>
                <label>Priority<input name="priority" type="number" value="${detail.priority || 100}" /></label>
                <label class="settings-check-option"><input type="checkbox" name="is_allowed" ${detail.is_allowed ? "checked" : ""} /><span>Allow this option to remain live</span></label>
                <label class="settings-form-span">Source note<textarea name="source_note" rows="3">${detail.source_note || ""}</textarea></label>
              </div>
            </form>
          `
          : `
            <section class="settings-provider-summary">
              <div class="settings-provider-grid">
                <div class="settings-provider-field"><span class="settings-provider-label">Area</span>${renderProviderFieldValue(detail.delivery_area_label, "Not set")}</div>
                <div class="settings-provider-field"><span class="settings-provider-label">Area code</span>${renderProviderFieldValue(detail.delivery_area_code, "Not set")}</div>
                <div class="settings-provider-field"><span class="settings-provider-label">Option</span>${renderProviderFieldValue(detail.service_level_code ? titleCase(detail.service_level_code) : titleCase(detail.fulfillment_method_code), "Not set")}</div>
                <div class="settings-provider-field"><span class="settings-provider-label">Charge</span>${renderProviderFieldValue(money(detail.customer_charge_amount), "Not set")}</div>
                <div class="settings-provider-field"><span class="settings-provider-label">Store</span>${renderProviderFieldValue(detail.store_code?.toUpperCase(), "Not set")}</div>
                <div class="settings-provider-field"><span class="settings-provider-label">Allowed</span>${renderProviderFieldValue(detail.is_allowed ? "Live at checkout" : "Blocked from checkout", "Not set")}</div>
                <div class="settings-provider-field"><span class="settings-provider-label">Priority</span>${renderProviderFieldValue(String(detail.priority ?? ""), "Not set")}</div>
                <div class="settings-provider-field"><span class="settings-provider-label">Area group</span>${renderProviderFieldValue(detail.area_group ? titleCase(detail.area_group) : "", "No group")}</div>
                <div class="settings-provider-field settings-provider-field-span"><span class="settings-provider-label">Source note</span>${renderProviderFieldValue(detail.source_note, "No note yet.")}</div>
                <div class="settings-provider-field settings-provider-field-span"><span class="settings-provider-label">Price history</span>${
                  detail.price_history?.length
                    ? `<div class="settings-provider-value">${detail.price_history
                        .map(
                          (row) =>
                            `${row.is_active ? "Live" : "Retired"} · ${money(row.customer_charge_amount)}${row.retired_by ? ` · ${row.retired_by}` : ""}`,
                        )
                        .join("<br />")}</div>`
                    : renderProviderFieldValue("", "No history yet.")
                }</div>
              </div>
            </section>
          `
      }
    </aside>
  `;
};

const renderFallbackRuleDetail = () => {
  const meta = state.settingsFallbackRulesMeta || {};
  const detail = state.activeSettingsDetail;
  if (!detail) return "";
  const isEditing = state.activeSettingsMode === "edit";
  return `
    <aside class="drawer drawer-enter settings-drawer">
      <div class="dub-card-head">
        <div>
          <p class="dub-card-label">${detail.store_code?.toUpperCase()} · ${detail.state_code}</p>
          <h3 class="dub-heading-sm">${titleCase(detail.service_level_code)} fallback</h3>
        </div>
        <div class="settings-detail-actions">
          <button class="icon-btn" data-close-settings-drawer>×</button>
          <span class="status-chip">${detail.requires_unresolved_area ? "Unresolved only" : "Unsafe"}</span>
          ${!isEditing ? `<button class="dub-button dub-button-outline compact-btn" data-settings-edit>Edit</button>` : ""}
          ${isEditing ? `<button class="dub-button dub-button-outline compact-btn" data-settings-cancel-edit>Cancel edit</button>` : ""}
          ${isEditing ? `<button class="dub-button dub-button-primary compact-btn" type="submit" form="settings-fallback-rule-form">Save changes</button>` : ""}
        </div>
      </div>
      <div class="settings-pills">
        <span class="dub-feature-pill">${titleCase(detail.service_level_code)}</span>
        <span class="dub-feature-pill">${detail.history_count} version${Number(detail.history_count) === 1 ? "" : "s"}</span>
      </div>
      <div class="missing-fields-copy">This rule applies only when no canonical delivery area resolves. It must never override a resolved area.</div>
      ${
        isEditing
          ? `
            <form class="settings-form" id="settings-fallback-rule-form" data-settings-form>
              <div class="settings-form-grid">
                <label>State<input value="${detail.state_code || ""}" readonly /></label>
                <label>Fulfillment type<input value="${titleCase(detail.fulfillment_method_code || "")}" readonly /></label>
                <label>Option<select name="service_level_code" disabled>${renderSelectOptions(meta.service_level_options, detail.service_level_code || "", "Select option")}</select></label>
                <label>Customer charge<input name="customer_charge_amount" value="${detail.customer_charge_amount || ""}" required /></label>
                <label>Currency<select name="currency_code">${renderSelectOptions(meta.currency_options, detail.currency_code || "NGN")}</select></label>
                <label class="settings-check-option"><input type="checkbox" name="requires_unresolved_area" ${detail.requires_unresolved_area ? "checked" : ""} /><span>Apply only when area is unresolved</span></label>
                <label class="settings-form-span">Source note<textarea name="source_note" rows="3">${detail.source_note || ""}</textarea></label>
              </div>
            </form>
          `
          : `
            <section class="settings-provider-summary">
              <div class="settings-provider-grid">
                <div class="settings-provider-field"><span class="settings-provider-label">State</span>${renderProviderFieldValue(detail.state_code, "Not set")}</div>
                <div class="settings-provider-field"><span class="settings-provider-label">Option</span>${renderProviderFieldValue(titleCase(detail.service_level_code), "Not set")}</div>
                <div class="settings-provider-field"><span class="settings-provider-label">Charge</span>${renderProviderFieldValue(money(detail.customer_charge_amount), "Not set")}</div>
                <div class="settings-provider-field"><span class="settings-provider-label">Guard</span>${renderProviderFieldValue(detail.requires_unresolved_area ? "Unresolved area only" : "", "Unsafe")}</div>
                <div class="settings-provider-field settings-provider-field-span"><span class="settings-provider-label">Source note</span>${renderProviderFieldValue(detail.source_note, "No note yet.")}</div>
                <div class="settings-provider-field settings-provider-field-span"><span class="settings-provider-label">History</span>${
                  detail.history?.length
                    ? `<div class="settings-provider-value">${detail.history
                        .map(
                          (row) =>
                            `${row.is_active ? "Live" : "Retired"} · ${money(row.customer_charge_amount)}${row.retired_by ? ` · ${row.retired_by}` : ""}`,
                        )
                        .join("<br />")}</div>`
                    : renderProviderFieldValue("", "No history yet.")
                }</div>
              </div>
            </section>
          `
      }
    </aside>
  `;
};

const renderSameDayPolicyDetail = () => {
  const meta = state.settingsSameDayPoliciesMeta || {};
  const detail = state.activeSettingsDetail;
  if (!detail) return "";
  const isEditing = state.activeSettingsMode === "edit";
  return `
    <aside class="drawer drawer-enter settings-drawer">
      <div class="dub-card-head">
        <div>
          <p class="dub-card-label">${detail.store_code?.toUpperCase()} · ${detail.timezone_name}</p>
          <h3 class="dub-heading-sm">${titleCase(detail.service_level_code)} policy</h3>
        </div>
        <div class="settings-detail-actions">
          <button class="icon-btn" data-close-settings-drawer>×</button>
          <span class="status-chip">${detail.cutoff_time_local}</span>
          ${!isEditing ? `<button class="dub-button dub-button-outline compact-btn" data-settings-edit>Edit</button>` : ""}
          ${isEditing ? `<button class="dub-button dub-button-outline compact-btn" data-settings-cancel-edit>Cancel edit</button>` : ""}
          ${isEditing ? `<button class="dub-button dub-button-primary compact-btn" type="submit" form="settings-same-day-policy-form">Save changes</button>` : ""}
        </div>
      </div>
      <div class="settings-pills">
        <span class="dub-feature-pill">${detail.cutoff_time_local}</span>
        <span class="dub-feature-pill">${(detail.weekday_numbers || []).map(weekdayLabel).join(" · ")}</span>
        <span class="dub-feature-pill">${detail.history_count} version${Number(detail.history_count) === 1 ? "" : "s"}</span>
      </div>
      <div class="missing-fields-copy">This policy governs same-day availability in one place. Operators should not edit many area rows just to shift the cutoff.</div>
      ${
        isEditing
          ? `
            <form class="settings-form" id="settings-same-day-policy-form" data-settings-form>
              <div class="settings-form-grid">
                <label>Store<input value="${detail.store_code || ""}" readonly /></label>
                <label>Service<select name="service_level_code" disabled>${renderSelectOptions(meta.service_level_options, detail.service_level_code || "", "Select service")}</select></label>
                <label>Timezone<input value="${detail.timezone_name || ""}" readonly /></label>
                <label>Cutoff time<input name="cutoff_time_local" value="${detail.cutoff_time_local || ""}" placeholder="11:00" required /></label>
                <label class="settings-form-span">Active weekdays${renderCheckboxGroup("weekday_numbers", meta.weekday_options || [], (detail.weekday_numbers || []).map((value) => String(value)), "Choose the weekdays when same-day remains available.")}</label>
                <label class="settings-form-span">Source note<textarea name="source_note" rows="3">${detail.source_note || ""}</textarea></label>
              </div>
            </form>
          `
          : `
            <section class="settings-provider-summary">
              <div class="settings-provider-grid">
                <div class="settings-provider-field"><span class="settings-provider-label">Store</span>${renderProviderFieldValue(detail.store_code?.toUpperCase(), "Not set")}</div>
                <div class="settings-provider-field"><span class="settings-provider-label">Service</span>${renderProviderFieldValue(titleCase(detail.service_level_code), "Not set")}</div>
                <div class="settings-provider-field"><span class="settings-provider-label">Cutoff</span>${renderProviderFieldValue(detail.cutoff_time_local, "Not set")}</div>
                <div class="settings-provider-field"><span class="settings-provider-label">Timezone</span>${renderProviderFieldValue(detail.timezone_name, "Not set")}</div>
                <div class="settings-provider-field settings-provider-field-span"><span class="settings-provider-label">Weekdays</span>${renderProviderFieldValue((detail.weekday_numbers || []).map(weekdayLabel).join(" · "), "Not set")}</div>
                <div class="settings-provider-field settings-provider-field-span"><span class="settings-provider-label">Source note</span>${renderProviderFieldValue(detail.source_note, "No note yet.")}</div>
                <div class="settings-provider-field settings-provider-field-span"><span class="settings-provider-label">History</span>${
                  detail.history?.length
                    ? `<div class="settings-provider-value">${detail.history
                        .map(
                          (row) =>
                            `${row.is_active ? "Live" : "Retired"} · ${row.cutoff_time_local} · ${(row.weekday_numbers || []).map(weekdayLabel).join(" / ")}${row.retired_by ? ` · ${row.retired_by}` : ""}`,
                        )
                        .join("<br />")}</div>`
                    : renderProviderFieldValue("", "No history yet.")
                }</div>
              </div>
            </section>
          `
      }
    </aside>
  `;
};

const renderIntegrationDetail = () => {
  const meta = state.settingsIntegrationsMeta || {};
  const detail =
    state.activeSettingsRecordId === "__new__"
      ? {
          connection_code: "",
          connection_name: "",
          store_code: "trr",
          purpose_code: "checkout_quote",
          purpose_label: "",
          update_method: "plugin_api",
          status_code: "draft",
          backend_secret_configured: false,
          integration_enabled: false,
          provider_code: "",
          last_checked_at: "",
          approval_status: "draft",
          notes: "",
          availability: { can_edit: true, can_submit: true, can_approve: false },
        }
      : state.activeSettingsDetail;
  if (!detail) return "";
  const isEditing = state.activeSettingsMode === "edit" || state.activeSettingsRecordId === "__new__";
  return `
    <aside class="drawer drawer-enter settings-drawer">
      <div class="dub-card-head">
        <div>
          <p class="dub-card-label">${state.activeSettingsRecordId === "__new__" ? "New integration" : detail.store_code?.toUpperCase()}</p>
          <h3 class="dub-heading-sm">${detail.connection_name || "Create integration"}</h3>
        </div>
        ${renderApprovalActions(
          detail,
          'data-settings-edit',
          'data-settings-cancel-edit',
          'settings-integration-form',
          'Create record',
          'Save changes',
          'data-settings-submit-approval',
          'data-settings-approve',
          'data-settings-reject',
        )}
      </div>
      ${
        isEditing
          ? `
            <form class="settings-form" id="settings-integration-form" data-settings-form>
              <div class="settings-form-grid">
                ${
                  state.activeSettingsRecordId === "__new__"
                    ? `<label>Connection code<input name="connection_code" value="${detail.connection_code || ""}" required /></label>`
                    : `<label>Connection code<input name="connection_code" value="${detail.connection_code || ""}" readonly /></label>`
                }
                <label>Connection name<input name="connection_name" value="${detail.connection_name || ""}" required /></label>
                <label>Store<select name="store_code">${renderSelectOptions(meta.store_options, detail.store_code || "trr")}</select></label>
                <label>Purpose<select name="purpose_code">${renderSelectOptions(meta.purpose_options, detail.purpose_code || "checkout_quote")}</select></label>
                <label>Purpose label<input name="purpose_label" value="${detail.purpose_label || ""}" required /></label>
                <label>Update method<select name="update_method">${renderSelectOptions(meta.update_method_options, detail.update_method || "plugin_api")}</select></label>
                <label>Status<select name="status_code">${renderSelectOptions(meta.status_options, detail.status_code || "draft")}</select></label>
                <label>Provider<select name="provider_code">${renderSelectOptions(meta.provider_options, detail.provider_code || "", "Select provider")}</select></label>
                <label>Last checked<input name="last_checked_at" value="${detail.last_checked_at || ""}" placeholder="2026-07-13T10:00:00+01:00" /></label>
                <label class="settings-check-option"><input type="checkbox" name="backend_secret_configured" ${detail.backend_secret_configured ? "checked" : ""} /><span>Backend secret has been provisioned</span></label>
                <label class="settings-check-option"><input type="checkbox" name="integration_enabled" ${detail.integration_enabled ? "checked" : ""} /><span>Integration is enabled</span></label>
                <label class="settings-form-span">Notes<textarea name="notes" rows="3">${detail.notes || ""}</textarea></label>
              </div>
            </form>
          `
          : `
            <section class="settings-provider-summary">
              <div class="settings-provider-grid">
                <div class="settings-provider-field"><span class="settings-provider-label">Connection</span>${renderProviderFieldValue(detail.connection_name, "Not set")}</div>
                <div class="settings-provider-field"><span class="settings-provider-label">Store</span>${renderProviderFieldValue(detail.store_code?.toUpperCase(), "Not set")}</div>
                <div class="settings-provider-field"><span class="settings-provider-label">Purpose</span>${renderProviderFieldValue(detail.purpose_label, "Not set")}</div>
                <div class="settings-provider-field"><span class="settings-provider-label">Update method</span>${renderProviderFieldValue(settingsOptionLabel(meta.update_method_options, detail.update_method), "Not set")}</div>
                <div class="settings-provider-field"><span class="settings-provider-label">Secret state</span>${renderProviderFieldValue(detail.backend_secret_configured ? "Provisioned on backend" : "Not provisioned", "Not set")}</div>
                <div class="settings-provider-field"><span class="settings-provider-label">Enabled</span>${renderProviderFieldValue(detail.integration_enabled ? "Enabled" : "Disabled", "Not set")}</div>
                <div class="settings-provider-field settings-provider-field-span"><span class="settings-provider-label">Notes</span>${renderProviderFieldValue(detail.notes, "No notes yet.")}</div>
              </div>
            </section>
          `
      }
    </aside>
  `;
};

const renderSettingsPage = () => {
  const sectionContent =
    state.settingsSection === "providers"
      ? renderProviderDirectory()
      : state.settingsSection === "deliveryRules"
        ? renderDeliveryRulesDirectory()
        : state.settingsSection === "fallbackRules"
          ? renderFallbackRulesDirectory()
          : state.settingsSection === "sameDayPolicies"
            ? renderSameDayPoliciesDirectory()
        : renderIntegrationsDirectory();

  return `
    ${renderTopHero({
      chips: [
        { label: "Admin settings", tone: "dub-pill-green" },
        { label: settingsSectionConfig[state.settingsSection].label, tone: "dub-pill-violet" },
      ],
      title: "Operational settings and routing control.",
      titleClass: "dub-display-wide",
      copy:
        state.settingsSection === "providers"
          ? "Manage delivery partners from one clean directory, then open a provider drawer only when you need to create, edit, or review the record."
          : state.settingsSection === "deliveryRules"
            ? "Manage the live delivery truth in one place: whether an option is allowed, what it costs now, and the history behind each change."
            : state.settingsSection === "fallbackRules"
              ? "Manage unresolved-area fallback charges explicitly so operators can change fallback behavior without corrupting canonical area rules."
              : state.settingsSection === "sameDayPolicies"
                ? "Manage the shared same-day cutoff and active weekdays in one place so availability policy changes do not require many area edits."
              : "Review the channel and middleware connections that power delivery pricing, pickup logic, and post-order operations.",
    })}
    <section class="queue-layout settings-layout">
      ${renderSettingsSectionRail()}
      ${sectionContent}
    </section>
  `;
};

const renderDiagnosticsSectionRail = () => `
  <aside class="queue-rail">
    <button class="queue-pill active" data-diagnostics-section="quoteAudits">
      <span>Quote Audits</span>
      <strong>${state.diagnosticsQuoteAudits?.total ?? 0}</strong>
    </button>
  </aside>
`;

const renderDiagnosticsPagination = () => {
  const queue = state.diagnosticsQuoteAudits || { total: 0, offset: 0, limit: state.diagnosticsLimit };
  const total = queue.total ?? 0;
  const limit = queue.limit ?? state.diagnosticsLimit;
  const offset = queue.offset ?? 0;
  const start = total === 0 ? 0 : offset + 1;
  const end = Math.min(offset + limit, total);
  const previousDisabled = offset <= 0;
  const nextDisabled = end >= total;
  return `
    <div class="table-pagination">
      <span class="dub-mono">Rows ${start}-${end} of ${total}</span>
      <div class="table-pagination-actions">
        <button class="icon-btn table-page-btn" aria-label="Previous page" title="Previous page" data-diagnostics-page-dir="prev" ${previousDisabled ? "disabled" : ""}>‹</button>
        <button class="icon-btn table-page-btn" aria-label="Next page" title="Next page" data-diagnostics-page-dir="next" ${nextDisabled ? "disabled" : ""}>›</button>
      </div>
    </div>
  `;
};

const renderDiagnosticsPage = () => {
  const queue = state.diagnosticsQuoteAudits || { items: [], total: 0, offset: 0, limit: state.diagnosticsLimit };
  return `
    ${renderTopHero({
      chips: [
        { label: "Diagnostics", tone: "dub-pill-violet" },
        { label: "Tech only", tone: "dub-pill-green" },
      ],
      title: "Quote audit history and mismatch visibility.",
      titleClass: "dub-display-wide",
      copy: "Read-only diagnostics for live quote behavior. Use this lane to inspect priced and unavailable decisions, spot mismatches, and open the full resolver detail in a drawer.",
    })}
    <section class="queue-layout settings-layout">
      ${renderDiagnosticsSectionRail()}
      <section class="settings-directory">
        <div class="search-card settings-search">
          <select data-diagnostics-store-filter>
            <option value="">All stores</option>
            <option value="trr" ${state.diagnosticsFilters.storeCode === "trr" ? "selected" : ""}>TRR</option>
            <option value="uby" ${state.diagnosticsFilters.storeCode === "uby" ? "selected" : ""}>UBY</option>
          </select>
          <select data-diagnostics-status-filter>
            <option value="">All statuses</option>
            <option value="priced" ${state.diagnosticsFilters.statusCode === "priced" ? "selected" : ""}>Priced</option>
            <option value="unavailable" ${state.diagnosticsFilters.statusCode === "unavailable" ? "selected" : ""}>Unavailable</option>
          </select>
          <label class="settings-check-option">
            <input type="checkbox" data-diagnostics-mismatch-filter ${state.diagnosticsFilters.mismatchOnly ? "checked" : ""} />
            <span>Mismatch only</span>
          </label>
          <button class="dub-button dub-button-outline" data-diagnostics-filter-apply>Apply</button>
        </div>
        <section class="dub-card table-card">
          <div class="dub-card-head">
            <div>
              <p class="dub-card-label">Quote Audits</p>
              <h3 class="dub-heading-sm">Recent resolver decisions</h3>
            </div>
            ${renderDiagnosticsPagination()}
          </div>
          ${
            queue.items.length
              ? `
                <div class="dub-table-wrap">
                  <table class="dub-table provider-table">
                    <thead>
                      <tr>
                        <th>Time</th>
                        <th>Audit ID</th>
                        <th>Route</th>
                        <th>Result</th>
                      </tr>
                    </thead>
                    <tbody>
                      ${queue.items
                        .map(
                          (row) => `
                            <tr class="provider-table-row" data-diagnostic-audit-id="${row.id}" tabindex="0" role="button" aria-label="Open quote audit ${row.id}">
                              <td><strong>${new Date(row.requested_at).toLocaleTimeString("en-NG", { hour: "2-digit", minute: "2-digit" })}</strong><span>${new Date(row.requested_at).toLocaleDateString("en-GB", { day: "2-digit", month: "short" })}</span></td>
                              <td><strong>${row.id.slice(0, 8)}</strong><span>${row.store_code.toUpperCase()}</span></td>
                              <td><strong>${row.delivery_area_code || row.store_code.toUpperCase() + " fallback"}</strong><span>${titleCase(row.fulfillment_method_code)} · ${row.service_level_code ? titleCase(row.service_level_code) : "Default"}</span></td>
                              <td><strong>${titleCase(row.result_status)}</strong><span>${row.quoted_amount ? `${money(row.quoted_amount)} · ${row.matched_source ? titleCase(row.matched_source) : "No source"}` : titleCase(row.reason_code || "no amount")}${row.mismatch_detected ? " · mismatch" : ""}</span></td>
                            </tr>
                          `,
                        )
                        .join("")}
                    </tbody>
                  </table>
                </div>
              `
              : `<div class="empty-copy">No quote audits match the current filters.</div>`
          }
        </section>
      </section>
    </section>
  `;
};

const renderTable = (queue, mode) => {
  const rows = queue?.items || [];
  if (!rows.length) {
    return `
      <section class="dub-card table-card">
        <div class="dub-card-head">
          <div>
            <p class="dub-card-label">${titleCase(queue?.active_bucket || "Queue")}</p>
            <h3 class="dub-heading-sm">No rows yet</h3>
          </div>
          ${renderPagination(queue, mode)}
        </div>
        <div class="empty-copy">When work enters this lane, it will appear here automatically.</div>
      </section>
    `;
  }

  return `
    <section class="dub-card table-card">
      <div class="dub-card-head">
        <div>
          <p class="dub-card-label">Active lane</p>
          <h3 class="dub-heading-sm">${titleCase(queue.active_bucket)}</h3>
        </div>
        ${renderPagination(queue, mode)}
      </div>
      <div class="dub-table-wrap">
      <table class="dub-table">
        <thead>
          <tr>
            ${mode === "orders" ? "<th></th>" : ""}
            <th>Order</th>
            <th>Customer</th>
            <th>Status</th>
            <th>Payment</th>
            <th>Total</th>
            <th>Proof</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          ${rows
            .map(
              (row) => `
                <tr>
                  ${mode === "orders" ? `<td><input type="checkbox" data-select-order="${row.id}" ${state.selectedOrderIds.has(row.id) ? "checked" : ""} /></td>` : ""}
                  <td><strong>${row.external_order_ref}</strong><span>${row.item_count} item(s)</span></td>
                  <td><strong>${row.customer_name}</strong></td>
                  <td><span class="status-chip">${titleCase(row.current_status)}</span>${row.blocked_reason ? `<small>${row.blocked_reason}</small>` : ""}</td>
                  <td>${titleCase(row.payment_state)}</td>
                  <td>${money(row.order_total_amount)}</td>
                  <td>${row.proof_status}</td>
                  <td><button class="dub-button dub-button-outline compact-btn" data-open-order="${row.id}">Open</button></td>
                </tr>
              `,
            )
            .join("")}
        </tbody>
      </table>
      </div>
    </section>
  `;
};

const financeRefundReadinessCopy = (detail) => {
  const latestPayment = detail.payment_snapshots?.[0] || null;
  const latestResolution = detail.resolutions?.[0] || null;
  const verifiedTargetReady =
    latestPayment?.verification_status === "verified" && Boolean(latestPayment?.provider_transaction_ref);
  const financeEffectCase =
    latestResolution &&
    ["refund_required", "full_refund", "partial_refund"].includes(latestResolution.financial_effect_mode || "");

  if (!financeEffectCase) {
    return "No approved refund lane is open on this order yet.";
  }
  if (latestResolution.current_status !== "approved") {
    return "Refund execution stays blocked until the finance-owned case is approved.";
  }
  if (!verifiedTargetReady) {
    return "Refund execution stays blocked until a verified payment target with provider reference is captured.";
  }
  return "Refund target is verified. Finance can record the refund effect from this drawer.";
};

const needsManualFinancePaymentReview = (detail) => {
  const latestPayment = detail.payment_snapshots?.[0] || null;
  if (detail.current_status === "finance_review") return true;
  if (!latestPayment) return true;
  if (["mismatch", "missing_reference"].includes(latestPayment.verification_status || "")) return true;
  if (["pending_settlement", "settlement_exception"].includes(latestPayment.settlement_status || "")) return true;
  return false;
};

const renderFinanceDrawerWorkspace = (detail, caseId) => {
  if (!canFinanceLane()) return "";
  const latestPayment = detail.payment_snapshots?.[0] || null;
  const settlementStatus = latestPayment?.settlement_status || "";
  const verificationStatus = latestPayment?.verification_status || "verified";
  const paymentStatus = latestPayment?.payment_status || "success";
  const paymentMethod = latestPayment?.payment_method_code || "card";
  const currencyCode = detail.currency_code || latestPayment?.currency_code || "NGN";
  const showManualReview = needsManualFinancePaymentReview(detail);
  return `
    <section class="order-detail-card">
      <div class="order-detail-card-head">
        <div class="order-detail-title-row">
          <span class="order-detail-icon order-detail-icon-orange">◔</span>
          <h3>Finance review</h3>
        </div>
      </div>
      <div class="order-detail-inline-panel">
        <strong>${detail.current_status === "finance_review" ? "Currently in finance review" : "Finance context available"}</strong>
        <span>${financeRefundReadinessCopy(detail)}</span>
      </div>
      <div class="detail-form-stack order-detail-finance-stack">
        ${
          showManualReview
            ? `
              <details class="detail-disclosure order-detail-finance-disclosure" data-finance-tools>
                <summary>Open manual payment review tools</summary>
                <form class="detail-form-grid" data-finance-payment-form>
                  <div class="detail-system-copy detail-form-span">
                    <strong>Provider source</strong>
                    <span>Manual review is inferred by Cart Titan for this tool. Provider code is not operator-editable here.</span>
                  </div>
                  <label>Payment method
                    <select name="payment_method_code">
                      ${renderOptions(financePaymentMethodOptions, paymentMethod)}
                    </select>
                  </label>
                  <label>Provider reference<input name="provider_transaction_ref" value="${latestPayment?.provider_transaction_ref || ""}" /></label>
                  <label class="detail-form-span">Captured amount
                    <div class="money-input-row">
                      <select name="currency_code">
                        ${renderOptions(financeCurrencyOptions.map((value) => ({ value, label: value })), currencyCode)}
                      </select>
                      <input name="amount_captured" type="number" inputmode="decimal" min="0" step="0.01" value="${latestPayment?.amount_captured || ""}" placeholder="0.00" />
                    </div>
                  </label>
                  <label>Verification
                    <select name="verification_status">
                      <option value="verified" ${selectedAttr(verificationStatus, "verified")}>Verified</option>
                      <option value="mismatch" ${selectedAttr(verificationStatus, "mismatch")}>Mismatch</option>
                      <option value="missing_reference" ${selectedAttr(verificationStatus, "missing_reference")}>Missing reference</option>
                    </select>
                  </label>
                  <label>Payment state
                    <select name="payment_status">
                      ${renderOptions(financePaymentStatusOptions, paymentStatus)}
                    </select>
                  </label>
                  <label>Settlement state
                    <select name="settlement_status">
                      ${renderOptions(financeSettlementStatusOptions, settlementStatus)}
                    </select>
                  </label>
                  <div class="detail-form-actions">
                    <button class="dub-button dub-button-primary" type="submit">Record payment review</button>
                  </div>
                </form>
              </details>
            `
            : `
              <div class="detail-system-copy">
                <strong>System-driven by default</strong>
                <span>Ymir should normally populate transaction reference, verification truth, and settlement posture here. Manual payment review stays hidden unless this order enters a finance exception lane.</span>
              </div>
            `
        }
        <form class="detail-note-form order-detail-note-form" data-finance-note-form>
          <label>Finance note<textarea name="note" rows="4" maxlength="500" placeholder="Add a note explaining this finance step..." data-finance-note-input></textarea></label>
          <div class="detail-note-meta"><span class="detail-note-counter" data-finance-note-counter>0 / 500</span></div>
          <div class="detail-form-actions">
            <button class="dub-button dub-button-outline" type="submit">Save finance note</button>
          </div>
        </form>
      </div>
      ${caseId ? `<p class="muted order-detail-footnote">This order already has a finance-relevant case open. Approval and refund-effect actions stay in the action menu.</p>` : ""}
    </section>
  `;
};

const renderOverrideOptions = (currentStatus) => {
  const currentIndex = workflowStatusOrder.indexOf(currentStatus);
  if (currentIndex <= 0) return "";
  return workflowStatusOrder
    .slice(0, currentIndex)
    .map((status) => `<option value="${status}">${titleCase(status)}</option>`)
    .join("");
};

const renderAuditTimeline = (timeline) => {
  if (!timeline.length) {
    return `<p class="muted">No audit history yet.</p>`;
  }
  return `
    <div class="audit-timeline audit-timeline-compact">
      ${timeline
        .map((event) => {
          const title = timelineEventLabels[event.event_type] || titleCase(event.event_type);
          const tone = timelineEventTone[event.event_type] || "neutral";
          const actor = getTimelineActor(event);
          const when = formatDateTime(getTimelineOccurredAt(event));
          const transition =
            event.from_status && event.to_status
              ? `<span class="audit-transition">${titleCase(event.from_status)} → ${titleCase(event.to_status)}</span>`
              : "";
          const note = event.note ? `<p class="audit-note">${event.note}</p>` : "";
          return `
            <article class="audit-card audit-card-compact tone-${tone}">
              <span class="audit-dot tone-${tone}"></span>
              <div class="audit-card-body">
                <div class="audit-card-top">
                  <div>
                    <strong>${title}</strong>
                    <p>${actor} · ${when}</p>
                  </div>
                  ${transition}
                </div>
              ${note}
              </div>
            </article>
          `;
        })
        .join("")}
    </div>
  `;
};

const renderProviderModeBadge = (provider) => {
  if (!provider) return "Not set";
  if (provider.supports_api && provider.integration_enabled) return "API-connected";
  if (provider.provider_mode === "provider_form") return "Provider form";
  if (provider.provider_mode === "sheet_update") return "Sheet-assisted";
  if (provider.provider_mode === "manual_update") return "Manual follow-up";
  return titleCase(provider.provider_mode);
};

const renderDeliveryWorkspace = (detail) => {
  const latestAssignment = detail.assignments?.[0] || null;
  const assignmentOptions = state.deliveryAssignmentOptions?.items || [];
  const requiredMethod = state.deliveryAssignmentOptions?.required_fulfillment_method_code;
  const canAssignProvider = detail.current_status === "ready" && can("provider.assign");
  const canRecordHandover = detail.current_status === "ready" && can("handover.record");
  const canRecordDeliveryUpdate =
    ["in_progress", "delivery_exception"].includes(detail.current_status) &&
    (can("provider_status.update") || can("delivery_cost.record"));
  const selectedProvider = latestAssignment
    ? assignmentOptions.find((item) => item.provider_code === latestAssignment.provider_code) || latestAssignment
    : assignmentOptions[0] || null;

  if (!canAssignProvider && !canRecordHandover && !canRecordDeliveryUpdate && !latestAssignment) {
    return "";
  }

  return `
    <section class="order-detail-card">
      <div class="order-detail-card-head">
        <div class="order-detail-title-row">
          <span class="order-detail-icon order-detail-icon-green">↗</span>
          <h3>Logistics dispatch</h3>
        </div>
      </div>
      ${
        latestAssignment
          ? `
            <div class="order-detail-inline-panel order-detail-inline-panel-stack">
              <div class="order-detail-copy-stack">
                <strong>${escapeHtml(latestAssignment.provider_name || titleCase(latestAssignment.provider_code))}</strong>
                <span>${titleCase(latestAssignment.provider_mode)} · ${latestAssignment.estimated_delivery_cost_amount ? `Est. ${money(latestAssignment.estimated_delivery_cost_amount)}` : "No estimate yet"}</span>
                <span>${latestAssignment.actual_delivery_cost_amount ? `Final cost ${money(latestAssignment.actual_delivery_cost_amount)}` : "Final delivery cost not recorded yet."}</span>
              </div>
              <div class="order-detail-chip-row">
                <span class="status-chip">${titleCase(latestAssignment.assignment_status || "assigned")}</span>
                <span class="status-chip">${escapeHtml(renderProviderModeBadge(selectedProvider))}</span>
              </div>
            </div>
          `
          : ""
      }
      ${
        canAssignProvider && !latestAssignment
          ? `
            <form class="detail-form-grid" data-delivery-assignment-form>
              <label>Approved provider
                <select name="provider_code" data-delivery-provider-select ${assignmentOptions.length ? "" : "disabled"}>
                  ${
                    assignmentOptions.length
                      ? assignmentOptions
                          .map(
                            (item) => `
                              <option value="${item.provider_code}" data-provider-mode="${item.provider_mode}">
                                ${item.provider_name} · ${titleCase(item.provider_mode)}
                              </option>
                            `,
                          )
                          .join("")
                      : `<option value="">No approved providers available</option>`
                  }
                </select>
              </label>
              <label>Provider mode
                <input name="provider_mode" data-delivery-provider-mode value="${assignmentOptions[0]?.provider_mode || ""}" readonly />
              </label>
              <label>Estimated delivery cost
                <input name="estimated_delivery_cost_amount" type="number" min="0" step="0.01" placeholder="3200.00" />
              </label>
              <label>Dispatch note
                <input name="note" placeholder="Assign based on approved route and availability" />
              </label>
              <div class="detail-form-actions detail-form-actions-span">
                <button class="dub-button dub-button-primary" type="submit" ${assignmentOptions.length ? "" : "disabled"}>Assign provider</button>
              </div>
            </form>
          `
          : ""
      }
      ${
        canRecordHandover && latestAssignment
          ? `
            <form class="detail-form-grid" data-delivery-handover-form>
              <input type="hidden" name="handover_mode" value="provider_dispatch" />
              <input type="hidden" name="handover_party_type" value="provider" />
              <label>Handover reference
                <input name="handover_party_ref" value="${escapeHtml(latestAssignment.provider_code || "")}" placeholder="Provider rider or desk ref" />
              </label>
              <label>Handover note
                <input name="note" placeholder="Bag handed to provider and out for delivery" />
              </label>
              <div class="detail-form-actions detail-form-actions-span">
                <button class="dub-button dub-button-outline" type="submit">Start delivery</button>
              </div>
            </form>
          `
          : ""
      }
      ${
        canRecordDeliveryUpdate && latestAssignment
          ? `
            <form class="detail-form-grid" data-delivery-update-form>
              <input type="hidden" name="provider_code" value="${latestAssignment.provider_code}" />
              <input type="hidden" name="provider_assignment_id" value="${latestAssignment.id}" />
              <label>Final provider cost
                <input name="actual_delivery_cost_amount" type="number" min="0" step="0.01" placeholder="3200.00" value="${latestAssignment.actual_delivery_cost_amount || ""}" />
              </label>
              <label>Update note
                <input name="status_note" placeholder="Delivered to customer or explain the issue reported" />
              </label>
              <div class="detail-form-actions detail-form-actions-span">
                <button class="dub-button dub-button-primary" type="submit" name="intent" value="delivered">Mark delivered</button>
                <button class="dub-button dub-button-outline" type="submit" name="intent" value="delivery_exception">Report issue</button>
              </div>
            </form>
          `
          : ""
      }
      ${
        canAssignProvider && !assignmentOptions.length
          ? `<p class="muted order-detail-footnote">No approved and compatible providers are available for this route yet. Approve or complete a provider record first.</p>`
          : ""
      }
      ${
        requiredMethod
          ? `<p class="muted order-detail-footnote">Required fulfillment method: ${titleCase(requiredMethod)}</p>`
          : ""
      }
    </section>
  `;
};

const renderSlipWorkspace = (detail) => {
  if (!can("print_batch.create")) return "";
  const printCount = detail.print_batch_ids?.length || 0;
  const hasPrintedBefore = printCount > 0;
  const latestPrintEvent = getLatestSlipPrintEvent(state.activeTimeline);
  const buttonLabel = hasPrintedBefore ? "Reprint slip" : "Print slip";
  return `
    <section class="order-detail-card">
      <div class="order-detail-card-head">
        <div class="order-detail-title-row">
          <span class="order-detail-icon order-detail-icon-blue">◫</span>
          <h3>Packing slip</h3>
        </div>
      </div>
      <div class="order-detail-card-row order-detail-card-row-space">
        <div class="order-detail-copy-stack">
          <strong>${hasPrintedBefore ? `Printed ${printCount} time${printCount === 1 ? "" : "s"}` : "Not printed yet"}</strong>
          <span>${latestPrintEvent ? `Last printed on ${formatDateTime(getTimelineOccurredAt(latestPrintEvent))}` : "Generate the first packing slip for this order."}</span>
        </div>
        <div class="order-detail-button-row">
          <button class="dub-button dub-button-outline" data-action="view-slip">View slip</button>
          <button class="dub-button dub-button-outline" data-action="print-one">${buttonLabel}</button>
        </div>
      </div>
    </section>
  `;
};

const renderDetailDrawer = () => {
  const detail = state.activeDetail;
  const caseId = detail.resolutions?.[0]?.id;
  const canFinance = can("payment_verification.review") || can("refund.approve");
  const workflowActions = [
    detail.current_status === "ready_to_pack" && can("order.pack.mark") ? `<button class="dub-button dub-button-primary" data-action="mark-picked">Mark picked</button>` : "",
    detail.current_status === "picked" && can("qc.perform") ? `<button class="dub-button dub-button-primary" data-action="mark-ready">Mark ready</button>` : "",
    detail.current_status === "picked" && can("qc.perform") ? `<button class="dub-button dub-button-outline" data-action="rework">Return for rework</button>` : "",
  ].filter(Boolean);
  const secondaryActions = [
    can("resolution.case.create")
      ? `<button class="dub-button dub-button-outline" data-action="cancel-case">Open cancellation case</button>`
      : "",
    canFinanceLane() && detail.current_status !== "finance_review"
      ? `<button class="dub-button dub-button-outline" data-action="send-finance-review">Send to finance review</button>`
      : "",
    caseId && canFinance
      ? `<button class="dub-button dub-button-outline" data-action="approve-case" data-case-id="${caseId}">Approve case</button><button class="dub-button dub-button-outline" data-action="refund-effect" data-case-id="${caseId}">Record refund</button>`
      : "",
  ]
    .filter(Boolean)
    .join("");
  const createdAt = getOrderCreatedAt(detail, state.activeTimeline);
  const lineSubtotal = (detail.lines || []).reduce((sum, line) => sum + Number(line.line_total_amount || 0), 0);
  const latestPayment = detail.payment_snapshots?.[0] || null;
  return `
    <aside class="drawer drawer-enter">
      <div class="order-detail-topbar">
        <div class="order-detail-badges">
          <span class="order-detail-pill">${detail.external_order_ref}</span>
          <span class="order-detail-pill order-detail-pill-status">${titleCase(detail.current_status)}</span>
        </div>
        <div class="order-detail-top-actions">
          ${
            secondaryActions
              ? `
                <details class="order-detail-menu">
                  <summary class="icon-btn" aria-label="More actions">…</summary>
                  <div class="order-detail-menu-panel">
                    ${secondaryActions}
                  </div>
                </details>
              `
              : ""
          }
          <button class="icon-btn" data-close-detail>×</button>
        </div>
      </div>
      <div class="order-detail-hero">
        <h2>${detail.customer_name_snapshot}</h2>
        <div class="order-detail-hero-grid">
          <div class="order-detail-summary-block">
            <span>Total amount</span>
            <strong>${money(detail.order_total_amount)}</strong>
          </div>
          <div class="order-detail-summary-block">
            <span>Cart Titan ID</span>
            <div class="order-detail-id-row">
              <strong class="dub-mono">${detail.id}</strong>
              <button class="icon-btn order-detail-copy-btn" data-copy-order-id aria-label="Copy Cart Titan ID">⧉</button>
            </div>
          </div>
        </div>
      </div>
      <section class="order-detail-card">
        <div class="order-detail-card-head">
          <div class="order-detail-title-row">
            <span class="order-detail-icon order-detail-icon-green">◉</span>
            <h3>Workflow state</h3>
          </div>
          ${
            workflowActions.length || (canOverrideOrderStatus() && renderOverrideOptions(detail.current_status))
              ? `
                <details class="order-detail-inline-menu">
                  <summary class="dub-button dub-button-outline">Change state</summary>
                  <div class="order-detail-inline-menu-panel">
                    ${workflowActions.join("")}
                    ${
                      canOverrideOrderStatus() && renderOverrideOptions(detail.current_status)
                        ? `
                          <form class="detail-form-grid order-detail-override-form" data-status-override-form>
                            <label>Move backward
                              <select name="target_status">
                                ${renderOverrideOptions(detail.current_status)}
                              </select>
                            </label>
                            <label>Reason
                              <input name="note" placeholder="Explain why this order is moving backward" />
                            </label>
                            <div class="detail-form-actions">
                              <button class="dub-button dub-button-outline" type="submit">Apply override</button>
                            </div>
                          </form>
                        `
                        : ""
                    }
                  </div>
                </details>
              `
              : ""
          }
        </div>
        <div class="order-detail-copy-stack">
          <strong>${titleCase(detail.current_status)}</strong>
          <span>${workflowStatusDescriptions[detail.current_status] || "Operational status currently active on this order."}</span>
        </div>
      </section>
      ${renderDeliveryWorkspace(detail)}
      ${renderSlipWorkspace(detail)}
      <section class="order-detail-card">
        <div class="order-detail-card-head">
          <div class="order-detail-title-row">
            <span class="order-detail-icon order-detail-icon-purple">□</span>
            <h3>Items (${detail.lines.length})</h3>
          </div>
        </div>
        <div class="order-detail-table-wrap">
          <table class="order-detail-table">
            <thead>
              <tr>
                <th>Item ID</th>
                <th>Quantity</th>
                <th>Price</th>
                <th>Total</th>
              </tr>
            </thead>
            <tbody>
              ${detail.lines
                .map(
                  (line) => `
                    <tr>
                      <td>
                        <strong>${escapeHtml(line.sku || line.product_name_snapshot || line.id || "—")}</strong>
                      </td>
                      <td>${escapeHtml(line.quantity_ordered)}</td>
                      <td>${money(line.unit_price_amount || line.line_total_amount)}</td>
                      <td>${money(line.line_total_amount)}</td>
                    </tr>
                  `,
                )
                .join("")}
            </tbody>
            <tfoot>
              <tr>
                <td colspan="3">Subtotal</td>
                <td>${money(lineSubtotal)}</td>
              </tr>
            </tfoot>
          </table>
        </div>
      </section>
      <section class="order-detail-card">
        <div class="order-detail-card-head">
          <div class="order-detail-title-row">
            <span class="order-detail-icon order-detail-icon-amber">▣</span>
            <h3>Payment evidence</h3>
          </div>
        </div>
        <div class="order-detail-inline-panel order-detail-evidence-panel">
          <div class="order-detail-evidence-copy">
            <strong>${latestPayment ? `${titleCase(latestPayment.verification_status || "verified")} payment evidence available` : "No payment evidence captured yet."}</strong>
            <span>${latestPayment ? `${latestPayment.provider_transaction_ref || "No reference"} · ${titleCase(latestPayment.payment_provider_code || "manual review")}` : "Upload a receipt, screenshot, or reference."}</span>
          </div>
          <button class="dub-button dub-button-outline" data-open-finance-tools>${latestPayment ? "Review payment evidence" : "Add payment evidence"}</button>
        </div>
      </section>
      ${renderFinanceDrawerWorkspace(detail, caseId)}
      <section class="order-detail-card">
        <div class="order-detail-card-head">
          <div class="order-detail-title-row">
            <span class="order-detail-icon order-detail-icon-blue">◌</span>
            <h3>Audit history</h3>
          </div>
          <button class="dub-button dub-button-outline" data-action="focus-history">View full history</button>
        </div>
        ${renderAuditTimeline(state.activeTimeline)}
      </section>
      <div class="order-detail-footer">
        <span>Drawer ID: ${detail.external_order_ref}</span>
        <span>Created: ${formatDateTime(createdAt)}</span>
      </div>
    </aside>
  `;
};

const renderPage = () => {
  if (!canAccessPage(state.page)) {
    return renderStaticPage("Restricted workspace", "This workspace is not available for your current role and permissions.", { restricted: true });
  }
  if (state.page === "overview") return renderOverview();
  if (state.page === "orders") return renderOrders();
  if (state.page === "deliveries") return renderDeliveries();
  if (state.page === "reports") {
    return renderFinanceReview();
  }
  if (state.page === "exports") {
    return renderStaticPage("Exports", "Snapshots, operational exports, and downstream packet outputs will live here.");
  }
  if (state.page === "settings") return renderSettingsPage();
  if (state.page === "diagnostics") return renderDiagnosticsPage();
  return renderStaticPage("Restricted workspace", "This workspace is not available for your current role and permissions.", { restricted: true });
};

const bindEvents = () => {
  app.addEventListener("submit", async (event) => {
    const form = event.target instanceof HTMLFormElement ? event.target.closest("[data-login-form]") : null;
    if (form instanceof HTMLFormElement) {
      event.preventDefault();
      await handleLogin(form);
      return;
    }

    const providerForm = event.target instanceof HTMLFormElement ? event.target.closest("[data-provider-form]") : null;
    if (providerForm instanceof HTMLFormElement) {
      event.preventDefault();
      await saveProvider(providerForm);
      return;
    }

    const settingsForm = event.target instanceof HTMLFormElement ? event.target.closest("[data-settings-form]") : null;
    if (settingsForm instanceof HTMLFormElement) {
      event.preventDefault();
      await saveSettingsRecord(settingsForm);
      return;
    }

    const financePaymentForm = event.target instanceof HTMLFormElement ? event.target.closest("[data-finance-payment-form]") : null;
    if (financePaymentForm instanceof HTMLFormElement) {
      event.preventDefault();
      await saveFinancePaymentReview(financePaymentForm);
      return;
    }

    const financeNoteForm = event.target instanceof HTMLFormElement ? event.target.closest("[data-finance-note-form]") : null;
    if (financeNoteForm instanceof HTMLFormElement) {
      event.preventDefault();
      await saveFinanceNote(financeNoteForm);
      return;
    }

    const deliveryAssignmentForm = event.target instanceof HTMLFormElement ? event.target.closest("[data-delivery-assignment-form]") : null;
    if (deliveryAssignmentForm instanceof HTMLFormElement) {
      event.preventDefault();
      await saveDeliveryAssignment(deliveryAssignmentForm);
      return;
    }

    const deliveryHandoverForm = event.target instanceof HTMLFormElement ? event.target.closest("[data-delivery-handover-form]") : null;
    if (deliveryHandoverForm instanceof HTMLFormElement) {
      event.preventDefault();
      await saveDeliveryHandover(deliveryHandoverForm);
      return;
    }

    const deliveryUpdateForm = event.target instanceof HTMLFormElement ? event.target.closest("[data-delivery-update-form]") : null;
    if (deliveryUpdateForm instanceof HTMLFormElement) {
      event.preventDefault();
      await saveDeliveryUpdate(deliveryUpdateForm, event.submitter?.value || "delivered");
      return;
    }

    const quickPickForm = event.target instanceof HTMLFormElement ? event.target.closest("[data-quick-pick-form]") : null;
    if (quickPickForm instanceof HTMLFormElement) {
      event.preventDefault();
      await quickMarkPicked(quickPickForm);
      return;
    }

    const statusOverrideForm = event.target instanceof HTMLFormElement ? event.target.closest("[data-status-override-form]") : null;
    if (statusOverrideForm instanceof HTMLFormElement) {
      event.preventDefault();
      await submitStatusOverride(statusOverrideForm);
      return;
    }

  });

  app.addEventListener("click", async (event) => {
    const target = event.target.closest("button");
    if (!target) return;

    if (target.matches("[data-logout]")) {
      logout();
      return;
    }

    if (target.matches("[data-account-menu-toggle]")) {
      state.accountMenuOpen = !state.accountMenuOpen;
      render();
      return;
    }

    if (target.matches("[data-account-action]")) {
      state.accountMenuOpen = false;
      if (target.dataset.accountAction === "settings") {
        await navigate("settings");
        return;
      }
      if (target.dataset.accountAction === "diagnostics") {
        await navigate("diagnostics");
        return;
      }
      if (target.dataset.accountAction === "logout") {
        logout();
        return;
      }
    }

    if (target.matches("[data-page]")) {
      await navigate(target.dataset.page);
      return;
    }

    if (target.matches("[data-open-quick-pick]")) {
      state.quickPickOpen = true;
      render();
      return;
    }

    if (target.matches("[data-close-quick-pick]")) {
      state.quickPickOpen = false;
      render();
      return;
    }

    if (target.matches("[data-settings-section]")) {
      state.settingsSection = target.dataset.settingsSection;
      clearSettingsDrawer();
      resetSettingsPager();
      render();
      return;
    }

    if (target.matches("[data-provider-code]")) {
      await loadProviderDetail(target.dataset.providerCode);
      return;
    }

    if (target.matches("[data-close-provider-drawer]")) {
      clearSettingsDrawer();
      render();
      return;
    }

    if (target.matches("[data-settings-new]")) {
      state.activeSettingsRecordId = "__new__";
      state.activeSettingsDetail = null;
      state.activeSettingsMode = "new";
      state.activeProviderCode = null;
      state.activeProviderDetail = null;
      state.activeProviderMode = null;
      render();
      return;
    }

    if (target.matches("[data-close-settings-drawer]")) {
      clearSettingsDrawer();
      render();
      return;
    }

    if (target.matches("[data-settings-edit]")) {
      state.activeSettingsMode = "edit";
      render();
      return;
    }

    if (target.matches("[data-settings-cancel-edit]")) {
      state.activeSettingsMode = "view";
      render();
      return;
    }

    if (target.matches("[data-provider-edit]")) {
      state.activeProviderMode = "edit";
      resetProviderContractUpload();
      render();
      return;
    }

    if (target.matches("[data-provider-cancel-edit]")) {
      state.activeProviderMode = "view";
      resetProviderContractUpload();
      render();
      return;
    }

    if (target.matches("[data-provider-contract-retry]")) {
      await uploadProviderContract();
      return;
    }

    if (target.matches("[data-provider-contract-clear]")) {
      if (state.providerContractUpload?.status === "uploaded" && state.providerContractUpload?.contractId) {
        await removeProviderContract(state.providerContractUpload.contractId);
        resetProviderContractUpload();
      } else {
        resetProviderContractUpload();
      }
      render();
      return;
    }

    if (target.matches("[data-provider-contract-remove]")) {
      await removeProviderContract(target.dataset.providerContractRemove);
      render();
      return;
    }

    if (target.matches("[data-provider-submit-approval]")) {
      await safeRun(async () => {
        await api(`/settings/providers/${target.dataset.providerSubmitApproval}/submit`, { method: "POST" });
        await loadCurrentPageData();
      });
      return;
    }

    if (target.matches("[data-provider-approve]")) {
      await safeRun(async () => {
        await api(`/settings/providers/${target.dataset.providerApprove}/approve`, { method: "POST" });
        await loadCurrentPageData();
      });
      return;
    }

    if (target.matches("[data-provider-reject]")) {
      const reason = window.prompt("Why is this provider being rejected?");
      if (reason === null) return;
      await safeRun(async () => {
        await api(`/settings/providers/${target.dataset.providerReject}/reject`, {
          method: "POST",
          body: JSON.stringify({ reason }),
        });
        await loadCurrentPageData();
      });
      return;
    }

    if (target.matches("[data-order-bucket]")) {
      state.orderBucket = target.dataset.orderBucket;
      state.selectedOrderIds.clear();
      resetOrderPager();
      await loadQueue();
      return;
    }

    if (target.matches("[data-delivery-bucket]")) {
      state.deliveryBucket = target.dataset.deliveryBucket;
      resetDeliveryPager();
      await loadQueue();
      return;
    }

    if (target.matches("[data-finance-bucket]")) {
      state.financeBucket = target.dataset.financeBucket;
      resetFinanceSelection();
      resetFinancePager();
      await loadQueue();
      return;
    }

    if (target.matches("[data-search-submit]")) {
      state.search = app.querySelector("[data-search-input]")?.value || "";
      resetOrderPager();
      resetDeliveryPager();
      resetFinanceSelection();
      resetFinancePager();
      await loadQueue();
      return;
    }

    if (target.matches("[data-settings-search-submit]")) {
      setCurrentSettingsSearch(app.querySelector("[data-settings-search-input]")?.value || "");
      resetSettingsPager();
      render();
      return;
    }

    if (target.matches("[data-page-dir]")) {
      const direction = target.dataset.pageDir;
      const mode = target.dataset.pageMode;
      if (mode === "orders") {
        state.orderOffset = Math.max(0, state.orderOffset + (direction === "next" ? state.orderLimit : -state.orderLimit));
      } else if (mode === "reports") {
        resetFinanceSelection();
        state.financeOffset = Math.max(0, state.financeOffset + (direction === "next" ? state.financeLimit : -state.financeLimit));
      } else {
        state.deliveryOffset = Math.max(0, state.deliveryOffset + (direction === "next" ? state.deliveryLimit : -state.deliveryLimit));
      }
      await loadQueue();
      return;
    }

    if (target.matches("[data-settings-page-dir]")) {
      const direction = target.dataset.settingsPageDir;
      setCurrentSettingsOffset(currentSettingsOffset() + (direction === "next" ? state.settingsLimit : -state.settingsLimit));
      render();
      return;
    }

    if (target.matches("[data-diagnostics-filter-apply]")) {
      state.diagnosticsFilters.storeCode = app.querySelector("[data-diagnostics-store-filter]")?.value || "";
      state.diagnosticsFilters.statusCode = app.querySelector("[data-diagnostics-status-filter]")?.value || "";
      state.diagnosticsFilters.mismatchOnly = Boolean(app.querySelector("[data-diagnostics-mismatch-filter]")?.checked);
      resetDiagnosticsPager();
      await loadQueue();
      return;
    }

    if (target.matches("[data-diagnostics-page-dir]")) {
      const direction = target.dataset.diagnosticsPageDir;
      state.diagnosticsOffset = Math.max(0, state.diagnosticsOffset + (direction === "next" ? state.diagnosticsLimit : -state.diagnosticsLimit));
      await loadQueue();
      return;
    }

    if (target.matches("[data-settings-submit-approval]")) {
      await safeRun(async () => {
        await api(`${settingsSectionConfig[state.settingsSection].detailEndpoint(state.activeSettingsRecordId)}/submit`, { method: "POST" });
        await loadCurrentPageData();
      });
      return;
    }

    if (target.matches("[data-settings-approve]")) {
      await safeRun(async () => {
        await api(`${settingsSectionConfig[state.settingsSection].detailEndpoint(state.activeSettingsRecordId)}/approve`, { method: "POST" });
        await loadCurrentPageData();
      });
      return;
    }

    if (target.matches("[data-settings-reject]")) {
      const reason = window.prompt("Why is this record being rejected?");
      if (reason === null) return;
      await safeRun(async () => {
        await api(`${settingsSectionConfig[state.settingsSection].detailEndpoint(state.activeSettingsRecordId)}/reject`, {
          method: "POST",
          body: JSON.stringify({ reason }),
        });
        await loadCurrentPageData();
      });
      return;
    }

    if (target.matches("[data-print-selected]")) {
      await handlePrintOrderIds([...state.selectedOrderIds], "Batch printed from Cart Titan");
      return;
    }

    if (target.matches("[data-finance-export-selected]")) {
      exportSelectedFinanceRows();
      return;
    }

    if (target.matches("[data-finance-clear-selection]")) {
      resetFinanceSelection();
      render();
      return;
    }

    if (target.matches("[data-open-order]")) {
      state.activeProviderCode = null;
      state.activeProviderDetail = null;
      state.activeProviderMode = null;
      await loadDetail(target.dataset.openOrder);
      return;
    }

    if (target.matches("[data-close-detail]")) {
      state.activeOrderId = null;
      state.activeDetail = null;
      state.activeTimeline = [];
      state.deliveryAssignmentOptions = null;
      render();
      return;
    }

    if (target.matches("[data-close-overlay]")) {
      state.activeOrderId = null;
      state.activeDetail = null;
      state.activeTimeline = [];
      state.activeProviderCode = null;
      state.activeProviderDetail = null;
      state.activeProviderMode = null;
      state.activeSettingsRecordId = null;
      state.activeSettingsDetail = null;
      state.activeSettingsMode = null;
      state.activeDiagnosticAuditId = null;
      state.activeDiagnosticAuditDetail = null;
      state.quickPickOpen = false;
      render();
      return;
    }

    if (target.matches("[data-copy-order-id]")) {
      await navigator.clipboard.writeText(state.activeDetail?.id || "");
      state.error = "";
      render();
      return;
    }

    if (target.matches("[data-open-finance-tools]")) {
      const financeTools = app.querySelector("[data-finance-tools]");
      if (financeTools instanceof HTMLDetailsElement) {
        financeTools.open = true;
        financeTools.scrollIntoView({ block: "nearest", behavior: "smooth" });
      }
      const noteInput = app.querySelector("[data-finance-note-input]");
      if (noteInput instanceof HTMLTextAreaElement && !financeTools) {
        noteInput.focus();
      }
      return;
    }

    if (target.matches("[data-close-diagnostic-drawer]")) {
      state.activeDiagnosticAuditId = null;
      state.activeDiagnosticAuditDetail = null;
      render();
      return;
    }

    if (target.matches("[data-action]")) {
      await handleAction(target.dataset.action, target.dataset.caseId);
      return;
    }

    if (state.accountMenuOpen) {
      state.accountMenuOpen = false;
      render();
    }
  });

  app.addEventListener("change", (event) => {
    const input = event.target.closest("[data-select-order]");
    if (!input) return;
    if (input.checked) state.selectedOrderIds.add(input.dataset.selectOrder);
    else state.selectedOrderIds.delete(input.dataset.selectOrder);
    render();
  });

  app.addEventListener("change", (event) => {
    const target = event.target;
    if (!(target instanceof HTMLInputElement)) return;
    if (target.matches("[data-select-all-finance]")) {
      const rows = financeVisibleRows();
      if (target.checked) rows.forEach((row) => state.selectedFinanceIds.add(row.id));
      else rows.forEach((row) => state.selectedFinanceIds.delete(row.id));
      render();
      return;
    }
    if (!target.matches("[data-select-finance]")) return;
    if (target.checked) state.selectedFinanceIds.add(target.dataset.selectFinance);
    else state.selectedFinanceIds.delete(target.dataset.selectFinance);
    render();
  });

  app.addEventListener("change", (event) => {
    const target = event.target;
    if (!(target instanceof HTMLSelectElement)) return;
    if (!target.matches("[data-delivery-provider-select]")) return;
    const form = target.closest("form");
    const selectedOption = target.selectedOptions?.[0];
    const modeField = form?.querySelector('[data-delivery-provider-mode]');
    if (modeField instanceof HTMLInputElement) {
      modeField.value = selectedOption?.dataset.providerMode || "";
    }
  });

  app.addEventListener("click", async (event) => {
    if (event.target.closest("button, input, textarea, select")) return;
    const providerRow = event.target.closest("[data-provider-code]");
    if (providerRow && state.page === "settings") {
      await loadProviderDetail(providerRow.dataset.providerCode);
      return;
    }
    const financeRow = event.target.closest("[data-finance-order-id]");
    if (financeRow && state.page === "reports") {
      await loadDetail(financeRow.dataset.financeOrderId);
      return;
    }
    const settingsRow = event.target.closest("[data-settings-row-id]");
    if (settingsRow && state.page === "settings") {
      await loadSettingsDetail(settingsRow.dataset.settingsRowId);
      return;
    }
    const diagnosticsRow = event.target.closest("[data-diagnostic-audit-id]");
    if (diagnosticsRow && state.page === "diagnostics") {
      await loadDiagnosticAuditDetail(diagnosticsRow.dataset.diagnosticAuditId);
    }
  });

  app.addEventListener("keydown", async (event) => {
    const financeRow = event.target.closest?.("[data-finance-order-id]");
    if (!financeRow || state.page !== "reports") return;
    if (event.key !== "Enter" && event.key !== " ") return;
    event.preventDefault();
    await loadDetail(financeRow.dataset.financeOrderId);
  });

  app.addEventListener("keydown", async (event) => {
    const providerRow = event.target.closest?.("[data-provider-code]");
    if (!providerRow || state.page !== "settings") return;
    if (event.key !== "Enter" && event.key !== " ") return;
    event.preventDefault();
    await loadProviderDetail(providerRow.dataset.providerCode);
  });

  app.addEventListener("keydown", async (event) => {
    const settingsRow = event.target.closest?.("[data-settings-row-id]");
    if (!settingsRow || state.page !== "settings") return;
    if (event.key !== "Enter" && event.key !== " ") return;
    event.preventDefault();
    await loadSettingsDetail(settingsRow.dataset.settingsRowId);
  });

  app.addEventListener("keydown", async (event) => {
    const diagnosticsRow = event.target.closest?.("[data-diagnostic-audit-id]");
    if (!diagnosticsRow || state.page !== "diagnostics") return;
    if (event.key !== "Enter" && event.key !== " ") return;
    event.preventDefault();
    await loadDiagnosticAuditDetail(diagnosticsRow.dataset.diagnosticAuditId);
  });

  app.addEventListener("change", async (event) => {
    const input = event.target;
    if (!(input instanceof HTMLInputElement)) return;
    if (!input.matches("[data-provider-contract-input]")) return;
    const file = input.files?.[0] || null;
    resetProviderContractUpload();
    state.providerContractUpload.file = file;
    state.providerContractUpload.fileName = file?.name || "";
    state.providerContractUpload.note = app.querySelector("[data-provider-contract-note]")?.value || "";
    if (!file) {
      render();
      return;
    }
    await uploadProviderContract();
  });

  app.addEventListener("input", (event) => {
    const target = event.target;
    if (!(target instanceof HTMLTextAreaElement)) return;
    if (!target.matches("[data-provider-contract-note]")) return;
    if (!state.providerContractUpload) resetProviderContractUpload();
    state.providerContractUpload.note = target.value;
  });

  app.addEventListener("input", (event) => {
    const target = event.target;
    if (!(target instanceof HTMLTextAreaElement)) return;
    if (!target.matches("[data-finance-note-input]")) return;
    const counter = app.querySelector("[data-finance-note-counter]");
    if (counter) {
      counter.textContent = `${target.value.length} / 500`;
    }
  });
};

window.addEventListener("popstate", async () => {
  const nextPage = pageFromPath(window.location.pathname);
  if (!canAccessPage(nextPage)) {
    state.page = firstAccessiblePage();
    syncLocationForPage(state.page);
    state.error = "You do not have access to that workspace.";
    render();
    return;
  }
  state.page = nextPage;
  state.search = "";
  resetOrderPager();
  resetDeliveryPager();
  resetFinanceSelection();
  resetFinancePager();
  state.activeOrderId = null;
  state.activeDetail = null;
  state.activeTimeline = [];
  state.deliveryAssignmentOptions = null;
  state.activeDiagnosticAuditId = null;
  state.activeDiagnosticAuditDetail = null;
  state.activeProviderCode = null;
  state.activeProviderDetail = null;
  state.activeProviderMode = null;
  state.quickPickOpen = false;
  await loadQueue();
});

const quickMarkPicked = async (form) => {
  const formData = new FormData(form);
  const orderOperationId = String(formData.get("order_operation_id") || "").trim();
  if (!orderOperationId) {
    state.error = "Scan or enter a Cart Titan order operation ID first.";
    render();
    return;
  }
  await safeRun(async () => {
    await api(`/orders/${orderOperationId}/mark-picked`, {
      method: "POST",
      body: JSON.stringify({ note: "Marked picked from quick scan lane" }),
    });
    state.quickPickFeedback = `Marked ${orderOperationId.slice(0, 8)} as picked.`;
    form.reset();
    form.querySelector('[name="order_operation_id"]')?.focus();
    if (state.page === "orders") {
      await loadCurrentPageData();
    }
  });
};

const submitStatusOverride = async (form) => {
  if (!state.activeDetail) return;
  const formData = new FormData(form);
  const targetStatus = String(formData.get("target_status") || "").trim();
  const note = String(formData.get("note") || "").trim();
  await postAction(`/orders/${state.activeDetail.id}/override-status`, {
    target_status: targetStatus,
    note: note || "Backward override applied from order drawer",
  });
};

const handleAction = async (action, caseId) => {
  const id = state.activeDetail.id;
  const latestAssignment = state.activeDetail.assignments?.[0];
  if (action === "print-one") return handlePrintOrderIds([id], "Single slip printed");
  if (action === "view-slip") {
    return openPackingSlipWindow([id], {
      recordPrintBatch: false,
      autoPrint: false,
    });
  }
  if (action === "focus-history") {
    const historyCard = app.querySelector(".audit-timeline");
    if (historyCard) historyCard.scrollIntoView({ block: "nearest", behavior: "smooth" });
    return;
  }
  if (action === "mark-picked") return postAction(`/orders/${id}/mark-picked`, { note: "Packed by picker and sent for QC" });
  if (action === "mark-ready") return postAction(`/orders/${id}/mark-ready`, { qc_note: "QC passed" });
  if (action === "rework") return postAction(`/orders/${id}/return-for-rework`, { qc_note: "Returned for packing correction" });
  if (action === "assign-provider") return postAction(`/deliveries/${id}/assign-provider`, { provider_code: "fez", provider_mode: "sheet_update", note: "Assigned from Cart Titan" });
  if (action === "handover") return postAction(`/deliveries/${id}/handover`, { handover_mode: "provider_dispatch", handover_party_type: "provider", handover_party_ref: "FEZ", note: "Handed over for delivery" });
  if (action === "delivered" && latestAssignment) {
    return postAction(`/deliveries/${id}/status-updates`, {
      provider_code: latestAssignment.provider_code,
      provider_assignment_id: latestAssignment.id,
      update_source_type: "internal_manual",
      provider_status_code: "delivered",
      mapped_internal_status: "delivered",
      status_note: "Marked delivered by operator",
    });
  }
  if (action === "exception" && latestAssignment) {
    return postAction(`/deliveries/${id}/status-updates`, {
      provider_code: latestAssignment.provider_code,
      provider_assignment_id: latestAssignment.id,
      update_source_type: "internal_manual",
      provider_status_code: "exception",
      mapped_internal_status: "delivery_exception",
      status_note: "Delivery exception recorded",
    });
  }
  if (action === "cancel-case") {
    return postAction(`/orders/${id}/resolution-cases`, {
      resolution_type: "cancellation",
      request_source: "customer_contact",
      request_channel: "operator",
      request_reason_code: "customer_request",
      request_reason_note: "Opened from order detail.",
      financial_effect_mode: "refund_required",
    });
  }
  if (action === "send-finance-review") {
    return postAction(`/orders/${id}/send-to-finance-review`, {
      note: "Flagged for finance-side review from Cart Titan.",
    });
  }
  if (action === "approve-case") return postAction(`/resolution-cases/${caseId}/approve`, { note: "Approved from Cart Titan", customer_visible_outcome: "Approved" });
  if (action === "refund-effect") {
    return postAction(`/resolution-cases/${caseId}/effects`, {
      effect_type: "refund",
      effect_status: "succeeded",
      target_system: "manual_finance",
      target_reference: state.activeDetail.payment_snapshots?.[0]?.provider_transaction_ref || null,
      note: "Refund/reversal recorded by finance.",
    });
  }
};

const renderAuthenticatedContent = () => {
  const sidebarSlot = app.querySelector(".js-sidebar-slot");
  const contentSlot = app.querySelector(".js-content-slot");
  const drawerSlot = app.querySelector(".js-drawer-slot");

  if (!sidebarSlot || !contentSlot || !drawerSlot) {
    app.innerHTML = renderShellFrame();
    return renderAuthenticatedContent();
  }

  sidebarSlot.innerHTML = renderSidebar();
  contentSlot.className = `dub-content workspace-column js-content-slot ${state.loading ? "is-loading" : ""}`;
  contentSlot.innerHTML = `
    ${renderToast()}
    <div class="page-stage">${renderPage()}</div>
  `;
  drawerSlot.innerHTML = state.activeDetail ? renderDetailDrawer() : state.page === "settings" && state.activeProviderCode ? renderProviderDetail() : "";
  if (!state.activeDetail && state.page === "orders" && state.quickPickOpen && can("order.pack.mark")) {
    drawerSlot.innerHTML = renderQuickPickDrawer();
  }
  if (!state.activeDetail && state.page === "settings" && state.activeSettingsRecordId) {
    drawerSlot.innerHTML =
      state.settingsSection === "deliveryRules"
        ? renderDeliveryRuleDetail()
        : state.settingsSection === "fallbackRules"
          ? renderFallbackRuleDetail()
          : state.settingsSection === "sameDayPolicies"
            ? renderSameDayPolicyDetail()
          : renderIntegrationDetail();
  }
  if (!state.activeDetail && state.page === "diagnostics" && state.activeDiagnosticAuditDetail) {
    const detail = state.activeDiagnosticAuditDetail;
    drawerSlot.innerHTML = `
      <aside class="drawer drawer-enter settings-drawer">
        <div class="dub-card-head">
          <div>
            <p class="dub-card-label">${detail.store_code.toUpperCase()} · ${detail.id.slice(0, 8)}</p>
            <h3 class="dub-heading-sm">${detail.delivery_area_code || "Fallback quote"} · ${detail.service_level_code ? titleCase(detail.service_level_code) : "Default option"}</h3>
          </div>
          <div class="settings-detail-actions">
            <button class="icon-btn" data-close-diagnostic-drawer>×</button>
            <span class="status-chip">${detail.mismatch_detected ? "Mismatch" : "Aligned"}</span>
          </div>
        </div>
        <div class="settings-pills">
          <span class="dub-feature-pill">${titleCase(detail.fulfillment_method_code)}</span>
          <span class="dub-feature-pill">${detail.normalized.status ? titleCase(detail.normalized.status) : "Unknown"}</span>
          <span class="dub-feature-pill">${new Date(detail.requested_at).toLocaleString("en-NG")}</span>
        </div>
        <section class="settings-provider-summary">
          <div class="settings-provider-grid">
            <div class="settings-provider-field"><span class="settings-provider-label">Store</span>${renderProviderFieldValue(detail.store_code.toUpperCase(), "Not set")}</div>
            <div class="settings-provider-field"><span class="settings-provider-label">Area</span>${renderProviderFieldValue(detail.delivery_area_code, "Unresolved area")}</div>
            <div class="settings-provider-field"><span class="settings-provider-label">State</span>${renderProviderFieldValue(detail.state_code, "Not set")}</div>
            <div class="settings-provider-field"><span class="settings-provider-label">Mismatch fields</span>${renderProviderFieldValue((detail.mismatch_fields || []).join(" · "), "No mismatch")}</div>
            <div class="settings-provider-field settings-provider-field-span"><span class="settings-provider-label">Normalized decision</span>${renderProviderFieldValue([titleCase(detail.normalized.status), detail.normalized.customer_charge_amount ? money(detail.normalized.customer_charge_amount) : null, detail.normalized.matched_source ? titleCase(detail.normalized.matched_source) : null, detail.normalized.reason_code ? titleCase(detail.normalized.reason_code) : null].filter(Boolean).join(" · "), "No normalized decision")}</div>
            <div class="settings-provider-field settings-provider-field-span"><span class="settings-provider-label">Legacy shadow</span>${renderProviderFieldValue([detail.legacy_shadow.status ? titleCase(detail.legacy_shadow.status) : null, detail.legacy_shadow.customer_charge_amount ? money(detail.legacy_shadow.customer_charge_amount) : null, detail.legacy_shadow.matched_source ? titleCase(detail.legacy_shadow.matched_source) : null, detail.legacy_shadow.reason_code ? titleCase(detail.legacy_shadow.reason_code) : null].filter(Boolean).join(" · "), "No shadow payload recorded")}</div>
          </div>
        </section>
      </aside>
    `;
  }
  const backdrop = app.querySelector(".drawer-backdrop");
  const hasOpenDrawer = Boolean(drawerSlot.innerHTML.trim());
  if (backdrop) {
    backdrop.classList.toggle("is-visible", hasOpenDrawer);
  }
};

const render = () => {
  if (state.user) {
    if (!canAccessPage(state.page)) {
      state.page = firstAccessiblePage();
    }
    if (!app.querySelector(".dub-shell")) {
      app.innerHTML = renderShellFrame();
    }
    renderAuthenticatedContent();
    return;
  }

  app.innerHTML = renderLogin();
};

bindEvents();
syncPageFromLocation();
refresh();
