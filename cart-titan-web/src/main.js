import "./styles.css";
import { detectWorkspaceSurface, mountSpecialSurface } from "./special-surfaces";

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
  orderFulfillmentFilter: "all",
  deliveryFulfillmentFilter: "all",
  orderServiceLevelFilter: "all",
  deliveryServiceLevelFilter: "all",
  orderLimit: 50,
  deliveryLimit: 50,
  financeLimit: 50,
  diagnosticsLimit: 50,
  productivityStartDate: new Date().toISOString().slice(0, 10),
  productivityEndDate: new Date().toISOString().slice(0, 10),
  orderOffset: 0,
  deliveryOffset: 0,
  financeOffset: 0,
  diagnosticsOffset: 0,
  search: "",
  dateFrom: "",
  dateTo: "",
  diagnosticsFilters: {
    storeCode: "",
    statusCode: "",
    mismatchOnly: false,
  },
  settingsLimit: 50,
  settingsSectionSearch: {
    providers: "",
    coverage: "",
    deliveryRules: "",
    fallbackRules: "",
    sameDayPolicies: "",
    integrations: "",
    users: "",
  },
  settingsSectionOffset: {
    providers: 0,
    coverage: 0,
    deliveryRules: 0,
    fallbackRules: 0,
    sameDayPolicies: 0,
    integrations: 0,
    users: 0,
  },
  selectedOrderIds: new Set(),
  selectedFinanceIds: new Set(),
  activeOrderId: null,
  activeDetail: null,
  activeTimeline: [],
  activeCustomerComms: null,
  customerCommsPageOrderId: null,
  customerCommsPageDetail: null,
  customerCommsPageData: null,
  customerCommsReplayResult: null,
  deliveryAssignmentOptions: null,
  deliveryMappingOptions: null,
  overview: null,
  orderQueue: null,
  deliveryQueue: null,
  exportManifest: null,
  financeQueue: null,
  settingsProviders: null,
  settingsProviderMeta: null,
  settingsCoverage: null,
  settingsCoverageMeta: null,
  settingsDeliveryRules: null,
  settingsDeliveryRulesMeta: null,
  settingsFallbackRules: null,
  settingsFallbackRulesMeta: null,
  settingsSameDayPolicies: null,
  settingsSameDayPoliciesMeta: null,
  settingsIntegrations: null,
  settingsIntegrationsMeta: null,
  settingsUsers: null,
  settingsUsersMeta: null,
  settingsLastCreatedUser: null,
  settingsUserModalOpen: false,
  settingsUserForm: {
    first_name: "",
    last_name: "",
    email: "",
    role_codes: [],
    send_welcome_email: true,
    is_active: true,
  },
  settingsUserDraftToken: "",
  settingsUserGeneratedPassword: "",
  diagnosticsQuoteAudits: null,
  productivityKpis: null,
  productivitySummary: null,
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
  toastTone: "error",
  quickPickFeedback: "",
  quickPickOpen: false,
  accountMenuOpen: false,
};

const app = document.querySelector("#app");
let toastTimerId = null;

if (!app) {
  throw new Error("Cart Titan app root was not found");
}

const workspaceSurface = detectWorkspaceSurface(window.location.hostname, window.location.pathname);

const navItems = [
  { key: "overview", label: "Overview" },
  { key: "orders", label: "Orders" },
  { key: "deliveries", label: "Logistics" },
  { key: "productivity", label: "Productivity" },
  { key: "reports", label: "Finance review" },
  { key: "exports", label: "Exports" },
];

const can = (permission) => state.user?.permissions?.includes(permission);
const hasRole = (roleCode) => state.user?.role_codes?.includes(roleCode);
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
const canApproveProviderSettings = () => canManageSettings() || can("provider.settings.approve");
const canReadProviderSettings = () => canManageSettings() || canApproveProviderSettings();
const canAccessOrdersWorkspace = () =>
  hasRole("order_processor") ||
  hasRole("order_processing_lead") ||
  hasRole("qc_operator") ||
  hasRole("customer_service") ||
  hasRole("finance_officer") ||
  hasRole("finance_lead") ||
  isHeadOps();
const canAccessLogisticsWorkspace = () =>
  hasRole("logistics_coordinator") || hasRole("logistics_tracker") || hasRole("logistics_lead") || isHeadOps();
const canAccessExportsWorkspace = () => can("queue.read");
const pagePaths = {
  overview: "/",
  orders: "/orders",
  deliveries: "/logistics",
  productivity: "/productivity",
  reports: "/finance-review",
  exports: "/exports",
  messages: "/customer-comms",
  settings: "/settings",
  diagnostics: "/diagnostics",
};
const pageAccess = {
  overview: () => true,
  orders: () => canAccessOrdersWorkspace(),
  deliveries: () => canAccessLogisticsWorkspace(),
  productivity: () => can("productivity.read"),
  reports: () => canFinanceLane(),
  exports: () => canAccessExportsWorkspace(),
  messages: () => canAccessOrdersWorkspace() || canAccessLogisticsWorkspace() || canFinanceLane(),
  settings: () => canReadProviderSettings(),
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
  coverage: {
    label: "Coverage",
    listEndpoint: "/settings/coverage",
    metaEndpoint: "/settings/coverage/meta",
    detailEndpoint: null,
    createEndpoint: null,
    updateEndpoint: null,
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
    createEndpoint: "/settings/fallback-rules",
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
  users: {
    label: "Users",
    listEndpoint: null,
    metaEndpoint: "/settings/users/meta",
    detailEndpoint: null,
    createEndpoint: "/settings/users",
    updateEndpoint: null,
  },
};

const canAccessPage = (page) => (pageAccess[page] ? pageAccess[page]() : false);
const visibleNavItems = () => navItems.filter((item) => canAccessPage(item.key));
const firstAccessiblePage = () => navItems.find((item) => canAccessPage(item.key))?.key || "overview";
const pageFromPath = (pathname) => Object.entries(pagePaths).find(([, path]) => path === pathname)?.[0] || "overview";
const syncPageFromLocation = () => {
  state.page = pageFromPath(window.location.pathname);
  if (state.page === "messages") {
    state.customerCommsPageOrderId = new URL(window.location.href).searchParams.get("order") || null;
  }
};
const syncLocationForPage = (page) => {
  const nextPath = pagePaths[page] || "/";
  const nextUrl =
    page === "messages" && state.customerCommsPageOrderId
      ? `${nextPath}?order=${encodeURIComponent(state.customerCommsPageOrderId)}`
      : nextPath;
  if (`${window.location.pathname}${window.location.search}` !== nextUrl) {
    window.history.pushState({}, "", nextUrl);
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
const fulfillmentMethodGroup = (value) => {
  const normalized = String(value || "").trim().toLowerCase();
  if (normalized === "locker_pickup") return "locker";
  if (normalized === "store_pickup" || normalized === "provider_pickup") return "pickup";
  return "delivery";
};
const fulfillmentGroupLabel = (value) => {
  const normalized = String(value || "").trim().toLowerCase();
  if (normalized === "locker") return "Locker";
  if (normalized === "pickup") return "Pickup";
  return "Delivery";
};
const serviceLevelLabel = (value) => {
  const normalized = String(value || "").trim().toLowerCase();
  if (normalized === "same_day") return "Same-day";
  if (normalized === "standard") return "Standard";
  if (normalized === "extended") return "Extended";
  if (normalized === "pickup") return "Pickup";
  if (normalized === "locker") return "Locker";
  return normalized ? titleCase(normalized) : "";
};
const fulfillmentLabel = (row) => row?.fulfillment_label || fulfillmentGroupLabel(row?.fulfillment_group_code || fulfillmentMethodGroup(row?.fulfillment_method_code));
const fulfillmentOptionLabel = (row) =>
  row?.fulfillment_option_label ||
  row?.pickup_location_label ||
  serviceLevelLabel(row?.service_level_code) ||
  "";
const fulfillmentDestinationLabel = (detail) =>
  detail?.destination_label ||
  [detail?.delivery_area_label || detail?.delivery_area_code, detail?.state_code].filter(Boolean).join(" · ") ||
  detail?.pickup_location_label ||
  detail?.route_name ||
  detail?.route_code ||
  "";
const deliveryAddressLabel = (detail) =>
  detail?.delivery_address_label ||
  [
    detail?.delivery_address_line_1,
    detail?.delivery_address_line_2,
    detail?.delivery_city,
    detail?.delivery_state,
    detail?.delivery_postcode,
    detail?.delivery_country,
  ]
    .filter(Boolean)
    .join(", ");
const needsDeliveryMapping = (detail) =>
  fulfillmentMethodGroup(detail?.fulfillment_method_code) === "delivery" &&
  (!detail?.delivery_area_code || !detail?.state_code || !detail?.coverage_code);
const activeFulfillmentFilter = (mode) => (mode === "deliveries" ? state.deliveryFulfillmentFilter : state.orderFulfillmentFilter);
const activeServiceLevelFilter = (mode) => (mode === "deliveries" ? state.deliveryServiceLevelFilter : state.orderServiceLevelFilter);
const buildQueueQuery = ({ path, bucket, search, limit, offset, fulfillment, serviceLevel, dateFrom, dateTo }) => {
  const params = new URLSearchParams({
    bucket,
    search,
    limit: String(limit),
    offset: String(offset),
  });
  if (fulfillment && fulfillment !== "all") {
    params.set("fulfillment", fulfillment);
  }
  if (serviceLevel && serviceLevel !== "all") {
    params.set("service_level", serviceLevel);
  }
  if (dateFrom) {
    params.set("date_from", dateFrom);
  }
  if (dateTo) {
    params.set("date_to", dateTo);
  }
  return `${path}?${params.toString()}`;
};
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
  delivery_dispatch_notification_requested: "Dispatch update requested",
  pickup_ready_email_requested: "Pickup email requested",
  pickup_collected: "Pickup collected",
  pickup_completed: "Pickup completed",
  order_feedback_notification_requested: "Order feedback requested",
  packing_overdue: "Packing overdue",
  pickup_ready_overdue: "Pickup ready overdue",
  customer_collection_overdue: "Customer collection overdue",
  dispatch_overdue: "Dispatch overdue",
  delivery_completion_overdue: "Delivery completion overdue",
  status_overridden: "Status override",
  sent_to_finance_review: "Sent to finance review",
  finance_note_added: "Finance note added",
};
const timelineEventTone = {
  slip_printed: "neutral",
  order_picked: "warning",
  qc_passed: "success",
  qc_failed: "danger",
  delivery_dispatch_notification_requested: "neutral",
  pickup_ready_email_requested: "neutral",
  pickup_collected: "success",
  pickup_completed: "success",
  order_feedback_notification_requested: "neutral",
  packing_overdue: "danger",
  pickup_ready_overdue: "danger",
  customer_collection_overdue: "warning",
  dispatch_overdue: "danger",
  delivery_completion_overdue: "danger",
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
const isStorePickupDetail = (detail) => detail?.fulfillment_method_code === "store_pickup";
const isFinanceQueueKey = (key) => String(key || "").toLowerCase().includes("finance");

const filterOrderRailQueue = (queue) => {
  if (!queue) return queue;
  return {
    ...queue,
    buckets: (queue.buckets || []).filter((bucket) => !isFinanceQueueKey(bucket.key)),
  };
};
const activeOrderReturnLabel = () => {
  if (state.page === "reports") return "Finance review";
  if (state.page === "deliveries") return "Logistics";
  const bucket = filterOrderRailQueue(state.orderQueue)?.buckets?.find((item) => item.key === state.orderBucket);
  return bucket?.label || "Orders";
};

const getPrintBlockReason = (order) => {
  if (!order) return "";
  if (order.blocked_reason) return String(order.blocked_reason);
  const status = String(order.current_status || "").toLowerCase();
  if (status === "finance_review") return "Only finance can complete the next step on this order.";
  if (status === "needs_resolution") return "Resolve the open order case before printing.";
  if (status === "delivery_exception") return "Resolve the delivery exception before printing.";
  if (status === "needs_printing") {
    if (order.is_actionable === false || (order.payment_state && order.payment_state !== "cleared")) {
      return "This order cannot move forward because payment is still on hold.";
    }
    const serviceLevel = String(order.service_level_code || "").toLowerCase();
    const deliveryLike = fulfillmentMethodGroup(order.fulfillment_method_code) === "delivery";
    if (deliveryLike && !["pickup", "locker"].includes(serviceLevel) && (!order.delivery_area_code || !order.state_code || !order.coverage_code)) {
      return "Delivery area mapping required before printing.";
    }
  }
  return "";
};

const getPrintReadiness = (order) => {
  const blockedReason = getPrintBlockReason(order);
  const printCount = order?.print_batch_ids?.length || order?.print_batch_count || 0;
  if (blockedReason) return { state: "blocked", label: "Not ready to print", reason: blockedReason };
  if (printCount > 0) return { state: "printed", label: `Printed ${printCount} time${printCount === 1 ? "" : "s"}`, reason: "" };
  if (order?.current_status === "needs_printing") return { state: "ready", label: "Ready to print", reason: "" };
  return { state: "neutral", label: "Print not needed", reason: "" };
};

const renderPrintReadinessPill = (order) => {
  const readiness = getPrintReadiness(order);
  if (readiness.state === "neutral") return "";
  return `<span class="print-readiness-pill print-readiness-${readiness.state}">${escapeHtml(readiness.label)}</span>`;
};

const knownOrderForPrint = (id) =>
  [state.activeDetail, ...(state.orderQueue?.items || [])].find((order) => String(order?.id || "") === String(id)) || null;

const firstKnownPrintBlock = (orderIds) =>
  orderIds
    .map((id) => {
      const order = knownOrderForPrint(id);
      return { order, reason: getPrintBlockReason(order) };
    })
    .find((item) => item.reason);

const printBlockedMessage = ({ order, reason }) =>
  `${order?.external_order_ref || "Order"} cannot be printed: ${reason}`;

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
      coverage: state.settingsCoverage,
      deliveryRules: state.settingsDeliveryRules,
      fallbackRules: state.settingsFallbackRules,
      sameDayPolicies: state.settingsSameDayPolicies,
      integrations: state.settingsIntegrations,
      users: state.settingsUsers,
    }[state.settingsSection] || { items: [] }
  ).items || [];
const currentSettingsMeta = () =>
  ({
    providers: state.settingsProviderMeta,
    coverage: state.settingsCoverageMeta,
    deliveryRules: state.settingsDeliveryRulesMeta,
    fallbackRules: state.settingsFallbackRulesMeta,
    sameDayPolicies: state.settingsSameDayPoliciesMeta,
    integrations: state.settingsIntegrationsMeta,
    users: state.settingsUsersMeta,
  }[state.settingsSection] || {});
const visibleSettingsSections = () => {
  const sections = [
    { key: "providers", label: "Delivery partners", count: state.settingsProviders?.items?.length ?? 0 },
    { key: "coverage", label: "Coverage", count: state.settingsCoverage?.items?.length ?? 0 },
    { key: "deliveryRules", label: "Delivery rules", count: state.settingsDeliveryRules?.items?.length ?? 0 },
    { key: "fallbackRules", label: "Fallback rules", count: state.settingsFallbackRules?.items?.length ?? 0 },
    { key: "sameDayPolicies", label: "Same-day policy", count: state.settingsSameDayPolicies?.items?.length ?? 0 },
    { key: "integrations", label: "Integrations", count: state.settingsIntegrations?.items?.length ?? 0 },
    { key: "users", label: "Users", count: state.settingsUsers?.total ?? state.settingsUsers?.items?.length ?? 0 },
  ];
  return canManageSettings() ? sections : sections.filter((section) => section.key === "providers");
};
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

const resetSettingsUserForm = () => {
  state.settingsUserForm = {
    first_name: "",
    last_name: "",
    email: "",
    role_codes: [],
    send_welcome_email: true,
    is_active: true,
  };
  state.settingsUserDraftToken = "";
  state.settingsUserGeneratedPassword = "";
};

const clearToast = ({ renderNow = false } = {}) => {
  if (toastTimerId) {
    window.clearTimeout(toastTimerId);
    toastTimerId = null;
  }
  state.error = "";
  state.toastTone = "error";
  if (renderNow) render();
};

const showToast = (message, tone = "error") => {
  state.error = message || "Something went wrong";
  state.toastTone = tone;
  if (toastTimerId) window.clearTimeout(toastTimerId);
  toastTimerId = window.setTimeout(() => {
    clearToast({ renderNow: true });
  }, 4600);
  render();
};

const safeRun = async (task, options = {}) => {
  const { showBusy = true, toastTone = "error", onError = null } = options;
  clearToast();
  try {
    if (showBusy) setLoading(true);
    await task();
    return true;
  } catch (error) {
    const message = error.message || "Something went wrong";
    if (typeof onError === "function") onError(message);
    showToast(message, toastTone);
    return false;
  } finally {
    if (showBusy) {
      state.loading = false;
      render();
    }
  }
};

const emptyCustomerCommsState = (reason = "Customer comms are temporarily unavailable from Ymir.") => ({
  status: "unavailable",
  source_ref: null,
  customer_name: state.activeDetail?.customer_name_snapshot || null,
  customer_email: null,
  unavailable_reason: reason,
  summary: {
    total_notifications: 0,
    sent: 0,
    pending: 0,
    processing: 0,
    failed: 0,
    suppressed: 0,
    retryable: 0,
  },
  items: [],
});

const loadOrderCustomerComms = async (orderId) => {
  try {
    return await api(`/orders/${orderId}/customer-comms`);
  } catch (error) {
    return emptyCustomerCommsState(error.message || "Customer comms are temporarily unavailable from Ymir.");
  }
};

const loadCurrentPageData = async () => {
  if (state.page === "overview") {
    state.overview = await api("/overview");
    state.orderQueue = null;
    state.deliveryQueue = null;
    if (canAccessOrdersWorkspace()) {
      state.orderQueue = await api("/orders?bucket=needs_printing&limit=6");
      if (!(state.orderQueue?.buckets || []).some((bucket) => bucket.key === "needs_printing") && state.orderQueue?.buckets?.length) {
        state.orderQueue = await api(`/orders?bucket=${state.orderQueue.buckets[0].key}&limit=6`);
      }
    }
    if (canAccessLogisticsWorkspace()) {
      state.deliveryQueue = await api("/deliveries?bucket=ready&limit=6");
    }
    return;
  }

  if (state.page === "exports") {
    state.exportManifest = await api("/exports/manifest");
    return;
  }

  if (state.page === "deliveries") {
    state.deliveryQueue = await api(
      buildQueueQuery({
        path: "/deliveries",
        bucket: state.deliveryBucket,
        search: state.search,
        limit: state.deliveryLimit,
        offset: state.deliveryOffset,
        fulfillment: state.deliveryFulfillmentFilter,
        serviceLevel: state.deliveryServiceLevelFilter,
        dateFrom: state.dateFrom,
        dateTo: state.dateTo,
      }),
    );
    return;
  }

  if (state.page === "orders") {
    if (isFinanceQueueKey(state.orderBucket)) {
      state.orderBucket = "needs_printing";
      state.orderOffset = 0;
    }
    state.orderQueue = await api(
      buildQueueQuery({
        path: "/orders",
        bucket: state.orderBucket,
        search: state.search,
        limit: state.orderLimit,
        offset: state.orderOffset,
        fulfillment: state.orderFulfillmentFilter,
        serviceLevel: state.orderServiceLevelFilter,
        dateFrom: state.dateFrom,
        dateTo: state.dateTo,
      }),
    );
    const visibleOrderBuckets = (state.orderQueue?.buckets || []).filter((bucket) => !isFinanceQueueKey(bucket.key));
    if (!visibleOrderBuckets.some((bucket) => bucket.key === state.orderBucket) && visibleOrderBuckets.length) {
      state.orderBucket = visibleOrderBuckets[0].key;
      state.orderQueue = await api(
        buildQueueQuery({
          path: "/orders",
          bucket: state.orderBucket,
          search: state.search,
          limit: state.orderLimit,
          offset: state.orderOffset,
          fulfillment: state.orderFulfillmentFilter,
          serviceLevel: state.orderServiceLevelFilter,
          dateFrom: state.dateFrom,
          dateTo: state.dateTo,
        }),
      );
    }
    return;
  }

  if (state.page === "reports") {
    state.financeQueue = await api(
      buildQueueQuery({
        path: "/orders",
        bucket: state.financeBucket,
        search: state.search,
        limit: state.financeLimit,
        offset: state.financeOffset,
        dateFrom: state.dateFrom,
        dateTo: state.dateTo,
      }),
    );
    const visibleIds = new Set((state.financeQueue?.items || []).map((row) => row.id));
    [...state.selectedFinanceIds].forEach((id) => {
      if (!visibleIds.has(id)) state.selectedFinanceIds.delete(id);
    });
    return;
  }

  if (state.page === "productivity") {
    const query = new URLSearchParams({
      start_date: state.productivityStartDate,
      end_date: state.productivityEndDate,
    });
    [state.productivityKpis, state.productivitySummary] = await Promise.all([api("/productivity/kpis"), api(`/productivity/summary?${query.toString()}`)]);
    return;
  }

  if (state.page === "messages") {
    if (!state.customerCommsPageOrderId) {
      state.customerCommsPageDetail = null;
      state.customerCommsPageData = null;
      return;
    }
    [state.customerCommsPageDetail, state.customerCommsPageData] = await Promise.all([
      api(`/orders/${state.customerCommsPageOrderId}`),
      loadOrderCustomerComms(state.customerCommsPageOrderId),
    ]);
    return;
  }

  if (state.page === "settings") {
    const [providers, providerMeta] = await Promise.all([api("/settings/providers"), api("/settings/providers/meta")]);
    state.settingsProviders = providers;
    state.settingsProviderMeta = providerMeta;
    if (canManageSettings()) {
      const [coverage, coverageMeta, deliveryRules, deliveryRulesMeta, fallbackRules, fallbackRulesMeta, sameDayPolicies, sameDayPoliciesMeta, integrations, integrationsMeta, users, usersMeta] = await Promise.all([
        api("/settings/coverage"),
        api("/settings/coverage/meta"),
        api("/settings/delivery-rules"),
        api("/settings/delivery-rules/meta"),
        api("/settings/fallback-rules"),
        api("/settings/fallback-rules/meta"),
        api("/settings/same-day-policies"),
        api("/settings/same-day-policies/meta"),
        api("/settings/integrations"),
        api("/settings/integrations/meta"),
        api("/settings/users"),
        api("/settings/users/meta"),
      ]);
      state.settingsCoverage = coverage;
      state.settingsCoverageMeta = coverageMeta;
      state.settingsDeliveryRules = deliveryRules;
      state.settingsDeliveryRulesMeta = deliveryRulesMeta;
      state.settingsFallbackRules = fallbackRules;
      state.settingsFallbackRulesMeta = fallbackRulesMeta;
      state.settingsSameDayPolicies = sameDayPolicies;
      state.settingsSameDayPoliciesMeta = sameDayPoliciesMeta;
      state.settingsIntegrations = integrations;
      state.settingsIntegrationsMeta = integrationsMeta;
      state.settingsUsers = users;
      state.settingsUsersMeta = usersMeta;
    } else {
      state.settingsSection = "providers";
      state.settingsCoverage = { items: [] };
      state.settingsCoverageMeta = null;
      state.settingsDeliveryRules = { items: [] };
      state.settingsDeliveryRulesMeta = null;
      state.settingsFallbackRules = { items: [] };
      state.settingsFallbackRulesMeta = null;
      state.settingsSameDayPolicies = { items: [] };
      state.settingsSameDayPoliciesMeta = null;
      state.settingsIntegrations = { items: [] };
      state.settingsIntegrationsMeta = null;
      state.settingsUsers = { items: [], total: 0 };
      state.settingsUsersMeta = null;
    }
    if (state.settingsSection === "providers" && state.activeProviderCode && state.activeProviderCode !== "__new__") {
      state.activeProviderDetail = await api(`/settings/providers/${state.activeProviderCode}`);
    }
    if (state.settingsSection !== "providers" && state.settingsSection !== "coverage" && state.settingsSection !== "users" && state.activeSettingsRecordId && state.activeSettingsRecordId !== "__new__") {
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
      [state.activeDetail, state.activeTimeline, state.activeCustomerComms] = await Promise.all([
        api(`/orders/${state.activeOrderId}`),
        api(`/orders/${state.activeOrderId}/timeline`),
        loadOrderCustomerComms(state.activeOrderId),
      ]);
      await loadDeliveryAssignmentOptions(state.activeOrderId, state.activeDetail);
      await loadDeliveryMappingOptions(state.activeOrderId, state.activeDetail);
    }
    if (state.page === "messages" && state.customerCommsPageOrderId) {
      [state.customerCommsPageDetail, state.customerCommsPageData] = await Promise.all([
        api(`/orders/${state.customerCommsPageOrderId}`),
        loadOrderCustomerComms(state.customerCommsPageOrderId),
      ]);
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

const loadDeliveryMappingOptions = async (orderId, detail = state.activeDetail) => {
  if (!orderId || !detail || !can("order.reconciliation.retry") || !needsDeliveryMapping(detail)) {
    state.deliveryMappingOptions = null;
    return;
  }
  state.deliveryMappingOptions = await api(`/orders/${orderId}/delivery-mapping-options`);
};

const navigate = async (page) => {
  if (!canAccessPage(page)) {
    showToast("You do not have access to that workspace.", "warning");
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
  state.activeCustomerComms = null;
  state.customerCommsPageDetail = null;
  state.customerCommsPageData = null;
  if (page !== "messages") {
    state.customerCommsPageOrderId = null;
  }
  state.deliveryAssignmentOptions = null;
  state.deliveryMappingOptions = null;
  state.activeDiagnosticAuditId = null;
  state.activeDiagnosticAuditDetail = null;
  if (page !== "settings") {
    clearSettingsDrawer();
    state.settingsSectionSearch = { providers: "", coverage: "", deliveryRules: "", fallbackRules: "", sameDayPolicies: "", integrations: "", users: "" };
    state.settingsSectionOffset = { providers: 0, coverage: 0, deliveryRules: 0, fallbackRules: 0, sameDayPolicies: 0, integrations: 0, users: 0 };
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
    [state.activeDetail, state.activeTimeline, state.activeCustomerComms] = await Promise.all([
      api(`/orders/${orderId}`),
      api(`/orders/${orderId}/timeline`),
      loadOrderCustomerComms(orderId),
    ]);
    await loadDeliveryAssignmentOptions(orderId, state.activeDetail);
    await loadDeliveryMappingOptions(orderId, state.activeDetail);
  });
};

const openCustomerCommsPage = async (orderId) => {
  if (!orderId) return;
  if (state.customerCommsPageOrderId !== orderId) {
    state.customerCommsReplayResult = null;
  }
  state.customerCommsPageOrderId = orderId;
  state.customerCommsPageDetail = state.activeDetail && state.activeDetail.id === orderId ? state.activeDetail : null;
  state.customerCommsPageData = state.activeOrderId === orderId ? state.activeCustomerComms : null;
  await navigate("messages");
};

const escapeCsvCell = (value) => `"${String(value ?? "").replaceAll('"', '""')}"`;

const downloadCsv = (filename, headers, rows) => {
  const csv = [headers.join(","), ...rows.map((row) => row.map(escapeCsvCell).join(","))].join("\n");
  const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
  const url = window.URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.append(link);
  link.click();
  link.remove();
  window.URL.revokeObjectURL(url);
};

const exportSelectedOrderRows = () => {
  const rows = (state.orderQueue?.items || []).filter((row) => state.selectedOrderIds.has(row.id));
  if (!rows.length) {
    showToast("Select at least one order row to export.", "warning");
    return;
  }

  downloadCsv(
    `orders-${state.orderBucket}-${new Date().toISOString().slice(0, 10)}.csv`,
    [
      "Order",
      "Customer",
      "Channel",
      "Route",
      "Fulfillment",
      "Service Level",
      "Status",
      "Payment",
      "Items",
      "Total",
      "Proof",
      "Provider",
      "Latest Event At",
    ],
    rows.map((row) => [
      row.external_order_ref,
      row.customer_name,
      titleCase(row.channel_code),
      row.route_code,
      fulfillmentLabel(row),
      serviceLevelLabel(row.service_level_code) || fulfillmentOptionLabel(row),
      titleCase(row.current_status),
      titleCase(row.payment_state),
      row.item_count,
      row.order_total_amount,
      row.proof_status,
      row.latest_provider_code || "",
      row.latest_operational_event_at ? new Date(row.latest_operational_event_at).toISOString() : "",
    ]),
  );
};

const exportSelectedFinanceRows = () => {
  const rows = (state.financeQueue?.items || []).filter((row) => state.selectedFinanceIds.has(row.id));
  if (!rows.length) {
    showToast("Select at least one finance row to export.", "warning");
    return;
  }

  const headers = ["Order", "Customer", "Channel", "Payment Status", "Settlement Status", "Last Updated"];
  downloadCsv(
    `finance-${state.financeBucket}-${new Date().toISOString().slice(0, 10)}.csv`,
    headers,
    rows.map((row) =>
      [
        row.external_order_ref,
        row.customer_name,
        titleCase(row.channel_code),
        titleCase(row.verification_status || row.payment_state),
        titleCase(row.settlement_status || "not_captured_yet"),
        new Date(row.latest_operational_event_at).toISOString(),
      ]
    ),
  );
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
  store_code: form.querySelector('[name="store_code"]')?.value || "",
  scope_type: form.querySelector('[name="scope_type"]')?.value || "state",
  state_code: form.querySelector('[name="state_code"]')?.value || "",
  geopolitical_zone_code: form.querySelector('[name="geopolitical_zone_code"]')?.value || "",
  fulfillment_method_code: form.querySelector('[name="fulfillment_method_code"]')?.value || "delivery",
  service_level_code: form.querySelector('[name="service_level_code"]')?.value || "",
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

const userFormPayload = () => ({
  first_name: state.settingsUserForm.first_name,
  last_name: state.settingsUserForm.last_name,
  email: state.settingsUserForm.email,
  role_codes: state.settingsUserForm.role_codes,
  send_welcome_email: state.settingsUserForm.send_welcome_email,
  is_active: state.settingsUserForm.is_active,
  password_draft_token: state.settingsUserDraftToken,
});

const invalidateUserPasswordDraft = () => {
  state.settingsUserDraftToken = "";
  state.settingsUserGeneratedPassword = "";
};

const userRoleLabel = (roleCode) =>
  state.settingsUsersMeta?.role_options?.find((option) => option.value === roleCode)?.label || titleCase(roleCode || "");

const userInitials = (row) => {
  const parts = [row.first_name, row.last_name].filter(Boolean);
  if (!parts.length) return (row.full_name || row.name || row.email || "U").slice(0, 2).toUpperCase();
  return parts.map((part) => part.slice(0, 1).toUpperCase()).join("").slice(0, 2);
};

const userRelativeTime = (value) => {
  if (!value) return "Never";
  const when = new Date(value);
  if (Number.isNaN(when.getTime())) return "Never";
  const diffMs = Date.now() - when.getTime();
  const diffHours = Math.round(diffMs / (1000 * 60 * 60));
  if (diffHours < 1) return "Just now";
  if (diffHours < 24) return `${diffHours} hour${diffHours === 1 ? "" : "s"} ago`;
  const diffDays = Math.round(diffHours / 24);
  if (diffDays < 30) return `${diffDays} day${diffDays === 1 ? "" : "s"} ago`;
  return when.toLocaleDateString("en-NG", { day: "2-digit", month: "short", year: "numeric" });
};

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
  provider_mode: form.querySelector('[name="provider_code"]')?.selectedOptions?.[0]?.dataset.providerMode || "",
  estimated_delivery_cost_amount: form.querySelector('[name="estimated_delivery_cost_amount"]')?.value?.trim() || null,
  note: form.querySelector('[name="note"]')?.value || "",
});

const deliveryMappingFormPayload = (form) => ({
  delivery_area_code: form.querySelector('[name="delivery_area_code"]')?.value || "",
  coverage_code: form.querySelector('[name="coverage_code"]')?.value || "",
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

const pickupNotificationFormPayload = (form) => ({
  note: form.querySelector('[name="note"]')?.value || "",
});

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

const generateSettingsUserPassword = async () => {
  await safeRun(async () => {
    if (
      !state.settingsUserForm.first_name.trim() ||
      !state.settingsUserForm.last_name.trim() ||
      !state.settingsUserForm.email.trim() ||
      !state.settingsUserForm.role_codes.length
    ) {
      throw new Error("Complete first name, last name, email, and at least one role before generating a password.");
    }
    const detail = await api("/settings/users/password-draft", {
      method: "POST",
      body: JSON.stringify({
        first_name: state.settingsUserForm.first_name,
        last_name: state.settingsUserForm.last_name,
        email: state.settingsUserForm.email,
        role_codes: state.settingsUserForm.role_codes,
      }),
    });
    state.settingsUserDraftToken = detail.draft_token;
    state.settingsUserGeneratedPassword = detail.temporary_password;
  });
};

const saveSettingsUser = async () => {
  await safeRun(async () => {
    if (!state.settingsUserDraftToken) {
      throw new Error("Generate a password before creating the user.");
    }
    const detail = await api("/settings/users", {
      method: "POST",
      body: JSON.stringify(userFormPayload()),
    });
    state.settingsLastCreatedUser = detail;
    state.settingsUsers = await api("/settings/users");
    state.settingsUserModalOpen = false;
    resetSettingsUserForm();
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

const saveDeliveryMapping = async (form) => {
  if (!state.activeDetail) return;
  await safeRun(async () => {
    await api(`/orders/${state.activeDetail.id}/delivery-mapping`, {
      method: "POST",
      body: JSON.stringify(deliveryMappingFormPayload(form)),
    });
    await refresh();
    showToast("Delivery mapping saved.", "success");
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

const savePickupNotification = async (form) => {
  if (!state.activeDetail) return;
  await safeRun(async () => {
    await api(`/deliveries/${state.activeDetail.id}/pickup-notification`, {
      method: "POST",
      body: JSON.stringify(pickupNotificationFormPayload(form)),
    });
    await refresh();
  });
};

const saveProductivityKpi = async (form) => {
  const teamCode = form.dataset.productivityKpiTeam;
  const metricCode = form.dataset.productivityKpiMetric;
  if (!teamCode || !metricCode) return;
  await safeRun(async () => {
    await api(`/productivity/kpis/${teamCode}/${metricCode}`, {
      method: "PUT",
      body: JSON.stringify({
        target_value: form.querySelector('[name="target_value"]')?.value || "0",
        period_code: "daily",
        is_active: Boolean(form.querySelector('[name="is_active"]')?.checked),
        notes: form.querySelector('[name="notes"]')?.value || "",
      }),
    });
    state.error = "KPI target saved.";
    state.toastTone = "success";
    await loadCurrentPageData();
  });
};

const retryCustomerComm = async (notificationId) => {
  const orderId = state.activeDetail?.id || state.customerCommsPageOrderId;
  if (!orderId || !notificationId) return;
  await safeRun(async () => {
    await api(`/orders/${orderId}/customer-comms/${notificationId}/retry`, {
      method: "POST",
    });
    if (state.activeDetail?.id === orderId) {
      state.activeCustomerComms = await loadOrderCustomerComms(orderId);
    }
    if (state.customerCommsPageOrderId === orderId) {
      state.customerCommsPageData = await loadOrderCustomerComms(orderId);
    }
  });
};

const replayCustomerComms = async () => {
  const orderId = state.activeDetail?.id || state.customerCommsPageOrderId;
  if (!orderId) return;
  await safeRun(async () => {
    const result = await api(`/orders/${orderId}/customer-comms/replay`, {
      method: "POST",
    });
    state.customerCommsReplayResult = result;
    if (state.activeDetail?.id === orderId) {
      state.activeCustomerComms = await loadOrderCustomerComms(orderId);
    }
    if (state.customerCommsPageOrderId === orderId) {
      state.customerCommsPageData = await loadOrderCustomerComms(orderId);
    }
    showToast(`Replay ${titleCase(result.status || "queued")}`, "success");
  });
};

const uploadProviderContract = async () => {
  if (!state.activeProviderCode || state.activeProviderCode === "__new__") {
    showToast("Save the provider draft before attaching contract metadata.", "warning");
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
    showToast(state.providerContractUpload.error);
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
    showToast("Choose at least one order to print.", "warning");
    return;
  }
  const knownBlock = firstKnownPrintBlock(uniqueIds);
  if (knownBlock) {
    showToast(printBlockedMessage(knownBlock), "warning");
    return;
  }
  const printWindow = window.open("about:blank", "_blank");
  if (!printWindow) {
    showToast("Allow pop-ups so Cart Titan can open the packing slip.", "warning");
    return;
  }
  printWindow.document.write("<p style=\"font-family: sans-serif; padding: 24px;\">Preparing packing slip PDF…</p>");
  printWindow.document.close();
  let printError = "";
  const ok = await safeRun(async () => {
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
  }, { onError: (message) => { printError = message; } });
  if (!ok) {
    printWindow.document.open();
    printWindow.document.write(renderPackingSlipErrorDocument(printError));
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
      clearToast();
    state.activeOrderId = null;
    state.activeDetail = null;
    state.activeTimeline = [];
    state.deliveryAssignmentOptions = null;
    state.deliveryMappingOptions = null;
      render();
    },
    { showBusy: false },
  );
};

const renderToast = () =>
  state.error
    ? `<div class="toast toast-${state.toastTone || "error"} toast-enter" role="status" aria-live="polite"><span class="toast-arrow">→</span><span>${escapeHtml(state.error)}</span></div>`
    : "";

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
                  ${canReadProviderSettings() ? `<button class="account-menu-item" data-account-action="settings">Settings</button>` : ""}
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
      ${copy ? `<p class="dub-lead">${copy}</p>` : ""}
    </div>
    <div class="dub-actions">${actions}</div>
  </header>
`;

const renderOverviewMetrics = () => {
  const overdueSummary = state.overview?.overdue_summary || { scope: "system", total: 0, items: [] };
  const overdueScopeLabel =
    overdueSummary.scope === "logistics"
      ? "Logistics overdue"
      : overdueSummary.scope === "order_processing"
        ? "Processing overdue"
        : "System overdue";
  const overdueNote =
    overdueSummary.items.length > 0
      ? overdueSummary.items.map((item) => `${item.count} ${item.label.toLowerCase()}`).join(" · ")
      : overdueSummary.scope === "logistics"
        ? "No dispatch or delivery SLA misses in this workspace."
        : overdueSummary.scope === "order_processing"
          ? "No upstream packing SLA misses in this workspace."
          : "No active SLA misses across the operation.";
  const cards = [
    {
      label: "Ready to pack",
      value: state.overview?.ready_to_pack ?? 0,
      note: "Orders cleared for packing work.",
      accent: "+live",
      tone: "is-up",
    },
    {
      label: "Picked",
      value: state.overview?.picked ?? 0,
      note: "Packed orders still pending quality review.",
      accent: "watch",
      tone: "is-up",
    },
    {
      label: "Ready dispatch",
      value: state.overview?.ready ?? 0,
      note: "Dispatch-ready orders waiting for provider handling.",
      accent: "lane",
      tone: "is-down",
    },
    {
      label: "Needs attention",
      value: state.overview?.needs_attention ?? 0,
      note: "Exceptions and issues needing active intervention.",
      accent: "urgent",
      tone: "is-neutral",
    },
    {
      label: overdueScopeLabel,
      value: overdueSummary.total ?? 0,
      note: overdueNote,
      accent: "sla",
      tone: "is-neutral",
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
                <span class="dub-delta ${card.tone}">${card.accent}</span>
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
  const canOpenOrders = canAccessOrdersWorkspace();
  return `
    <article class="dub-card dub-card-large stagger-2">
      <div class="dub-card-head">
        <div>
          <p class="dub-card-label">Lane performance</p>
          <h3 class="dub-heading-sm">Operational scorecard</h3>
        </div>
        ${canOpenOrders ? `<button class="dub-button dub-button-outline" data-page="orders">Open live queue</button>` : ""}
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
              : `<tr><td colspan="4" class="empty-table">${canOpenOrders ? "No live queue rows yet." : "This workspace does not own the packing queue."}</td></tr>`
          }
        </tbody>
      </table>
      </div>
    </article>
  `;
};

const renderOverviewEvents = () => {
  const deliveryRows = state.deliveryQueue?.items || [];
  const canOpenLogistics = canAccessLogisticsWorkspace();
  return `
    <article class="dub-card dub-stack-card stagger-3">
      <div class="dub-card-head">
        <div>
          <p class="dub-card-label">Live events</p>
          <h3 class="dub-heading-sm">What changed</h3>
        </div>
        <span class="dub-mono">${canOpenLogistics ? "Live feed" : "Shared context"}</span>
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
            : `<div class="empty-copy">${canOpenLogistics ? "No logistics movement yet." : "This workspace does not own the logistics lane."}</div>`
        }
      </div>
    </article>
  `;
};

const renderOverview = () => {
  const primaryAction = canAccessOrdersWorkspace()
    ? `<button class="dub-button dub-button-primary" data-page="orders">Open live queue</button>`
    : canAccessLogisticsWorkspace()
      ? `<button class="dub-button dub-button-primary" data-page="deliveries">Open logistics lane</button>`
      : "";

  return `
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
      ${primaryAction}
    `,
  })}
  ${renderOverviewMetrics()}
  <section class="dub-main-grid">
    ${renderOverviewScorecard()}
    ${renderOverviewEvents()}
  </section>
`;
};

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

const renderFulfillmentFilters = (queue, mode) => {
  const filters = queue?.fulfillment_filters || [];
  if (!filters.length) return "";
  const active = activeFulfillmentFilter(mode);
  const attr = mode === "deliveries" ? "data-delivery-fulfillment" : "data-order-fulfillment";
  return `
    <div class="fulfillment-filter-row">
      ${filters
        .map(
          (filter) => `
            <button class="fulfillment-filter-pill ${active === filter.key ? "active" : ""}" ${attr}="${filter.key}">
              ${filter.label}
            </button>
          `,
        )
        .join("")}
    </div>
  `;
};

const renderServiceLevelFilters = (queue, mode) => {
  const filters = queue?.service_level_filters || [];
  if (!filters.length) return "";
  const active = activeServiceLevelFilter(mode);
  const attr = mode === "deliveries" ? "data-delivery-service-level" : "data-order-service-level";
  return `
    <div class="fulfillment-filter-row">
      ${filters
        .map(
          (filter) => `
            <button class="fulfillment-filter-pill ${active === filter.key ? "active" : ""}" ${attr}="${filter.key}">
              ${filter.label}${typeof filter.count === "number" ? ` (${filter.count})` : ""}
            </button>
          `,
        )
        .join("")}
    </div>
  `;
};

const renderQueueDateRange = () => `
  <div class="queue-date-range">
    <label>
      <span>From</span>
      <input type="date" data-date-from value="${state.dateFrom}" />
    </label>
    <span class="queue-date-arrow">→</span>
    <label>
      <span>To</span>
      <input type="date" data-date-to value="${state.dateTo}" />
    </label>
    ${
      state.dateFrom || state.dateTo
        ? `<button class="queue-date-clear" data-date-filter-clear title="Clear date filter" aria-label="Clear date filter">×</button>`
        : ""
    }
  </div>
`;

const renderQueueExportButton = (mode) => {
  const attr = mode === "reports" ? "data-finance-export-selected" : "data-export-selected-orders";
  return `
    <button class="queue-export-button" ${attr}>
      <span class="queue-export-icon">↓</span>
      <span>Export</span>
      <span class="queue-export-caret">⌄</span>
    </button>
  `;
};

const renderQueueToolbar = (queue, mode) => `
  <div class="queue-toolbar">
    <div class="queue-toolbar-filters">
      ${mode === "reports" ? "" : renderFulfillmentFilters(queue, mode)}
      ${mode === "reports" ? "" : renderServiceLevelFilters(queue, mode)}
    </div>
    <div class="queue-toolbar-actions">
      ${renderQueueDateRange()}
      ${mode === "deliveries" ? "" : renderQueueExportButton(mode)}
    </div>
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
  const railQueue = filterOrderRailQueue(queue);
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
      actions: heroActions.join(""),
    })}
    ${renderSearch("Search order, customer, channel, or route")}
    ${renderQueueToolbar(queue, "orders")}
    <section class="queue-layout">
      ${renderQueueRail(railQueue, state.orderBucket, "data-order-bucket")}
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
        <p class="muted">Scan once to move a ready-to-pack order into picked without opening the full order detail page.</p>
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

const orderVisibleRows = () => state.orderQueue?.items || [];

const areAllVisibleOrderRowsSelected = () => {
  const rows = orderVisibleRows();
  return rows.length > 0 && rows.every((row) => state.selectedOrderIds.has(row.id));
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
        "Use one restricted workspace to scan finance-relevant orders, then open the shared order detail page for payment evidence, settlement posture, refund context, and notes.",
      actions: "",
    })}
    ${renderSearch("Search order, customer, or payment reference")}
    ${renderQueueToolbar(queue, "reports")}
    <section class="queue-layout">
      ${renderFinanceQueueRail(queue)}
      ${renderFinanceTable(queue)}
    </section>
  `;
};

const productivityProgressWidth = (metric) => {
  if (metric.attainment_percent === null || metric.attainment_percent === undefined) return 0;
  return Math.min(100, Math.max(0, Number(metric.attainment_percent)));
};

const renderProductivityMetricCard = (metric) => `
  <article class="dub-card productivity-metric-card">
    <div class="productivity-metric-head">
      <div>
        <p class="dub-card-label">${escapeHtml(metric.metric_label)}</p>
        <div class="dub-metric-row">
          <strong class="dub-metric">${Number(metric.actual_value || 0).toLocaleString("en-NG")}</strong>
          <span class="dub-delta ${Number(metric.attainment_percent || 0) >= 100 ? "is-up" : "is-neutral"}">
            ${metric.attainment_percent === null || metric.attainment_percent === undefined ? "no target" : `${Number(metric.attainment_percent).toLocaleString("en-NG", { maximumFractionDigits: 1 })}%`}
          </span>
        </div>
      </div>
      <span class="dub-mono">Target ${Number(metric.target_for_range || 0).toLocaleString("en-NG", { maximumFractionDigits: 2 })}</span>
    </div>
    <div class="productivity-progress" aria-hidden="true"><span style="width: ${productivityProgressWidth(metric)}%"></span></div>
  </article>
`;

const renderProductivityActorTable = (team) => `
  <div class="dub-table-wrap">
    <table class="dub-table">
      <thead>
        <tr>
          <th>Operator</th>
          <th>Total</th>
          ${team.metrics.map((metric) => `<th>${escapeHtml(metric.metric_label)}</th>`).join("")}
        </tr>
      </thead>
      <tbody>
        ${
          team.actors.length
            ? team.actors
                .map(
                  (actor) => `
                    <tr>
                      <td><strong>${escapeHtml(actor.actor_ref)}</strong></td>
                      <td>${Number(actor.total_actions || 0).toLocaleString("en-NG")}</td>
                      ${team.metrics
                        .map((metric) => {
                          const actorMetric = actor.metrics.find((row) => row.metric_code === metric.metric_code);
                          return `<td>${Number(actorMetric?.actual_value || 0).toLocaleString("en-NG")}</td>`;
                        })
                        .join("")}
                    </tr>
                  `,
                )
                .join("")
            : `<tr><td colspan="${team.metrics.length + 2}" class="empty-table">No tracked activity for this date range.</td></tr>`
        }
      </tbody>
    </table>
  </div>
`;

const renderProductivityKpiSettings = () => {
  const rows = state.productivityKpis?.kpis || [];
  if (!can("productivity.manage")) return "";
  return `
    <section class="dub-card table-card productivity-kpi-card">
      <div class="dub-card-head">
        <div>
          <p class="dub-card-label">KPI settings</p>
          <h3 class="dub-heading-sm">Daily targets</h3>
        </div>
      </div>
      <div class="productivity-kpi-grid">
        ${rows
          .map(
            (kpi) => `
              <form class="productivity-kpi-form" data-productivity-kpi-form data-productivity-kpi-team="${kpi.team_code}" data-productivity-kpi-metric="${kpi.metric_code}">
                <div>
                  <strong>${escapeHtml(kpi.metric_label)}</strong>
                  <span>${escapeHtml(kpi.team_label)}</span>
                </div>
                <label>Daily target<input name="target_value" type="number" min="0" step="1" value="${Number(kpi.target_value || 0)}" /></label>
                <label>Note<input name="notes" value="${escapeHtml(kpi.notes || "")}" placeholder="Optional" /></label>
                <label class="productivity-toggle"><input name="is_active" type="checkbox" ${kpi.is_active ? "checked" : ""} /> Active</label>
                <button class="dub-button dub-button-outline compact-btn" type="submit">Save</button>
              </form>
            `,
          )
          .join("")}
      </div>
    </section>
  `;
};

const renderProductivityPage = () => {
  const summary = state.productivitySummary;
  const teams = summary?.teams || [];
  return `
    ${renderTopHero({
      chips: [
        { label: "Productivity", tone: "dub-pill-green" },
        { label: `${summary?.day_count || 1} day window`, tone: "dub-pill-violet" },
      ],
      title: "KPI tracking for order processing and logistics.",
      titleClass: "dub-display-wide",
      copy: "Measure real operator actions from Cart Titan workflow events and compare them against the daily targets set by team leads.",
      actions: `
        <div class="productivity-date-filter">
          <label>Start<input data-productivity-start type="date" value="${state.productivityStartDate}" /></label>
          <label>End<input data-productivity-end type="date" value="${state.productivityEndDate}" /></label>
          <button class="dub-button dub-button-primary" data-productivity-filter-apply>Apply</button>
        </div>
      `,
    })}
    <section class="productivity-team-stack">
      ${
        teams.length
          ? teams
              .map(
                (team) => `
                  <section class="dub-card productivity-team-card">
                    <div class="dub-card-head">
                      <div>
                        <p class="dub-card-label">${escapeHtml(team.team_label)}</p>
                        <h3 class="dub-heading-sm">${Number(team.total_actions || 0).toLocaleString("en-NG")} tracked actions</h3>
                      </div>
                    </div>
                    <div class="productivity-metrics-grid">${team.metrics.map(renderProductivityMetricCard).join("")}</div>
                    ${renderProductivityActorTable(team)}
                  </section>
                `,
              )
              .join("")
          : `<section class="dub-card table-card"><div class="empty-copy">No productivity data is available yet.</div></section>`
      }
    </section>
    ${renderProductivityKpiSettings()}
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
    ${renderQueueToolbar(queue, "deliveries")}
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
  const sections = visibleSettingsSections();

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
            ${canManageSettings() ? `<button class="dub-button dub-button-primary" data-settings-new>New</button>` : ""}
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

const renderSettingsDirectoryCard = ({
  label,
  title,
  searchPlaceholder,
  newLabel = "New",
  showNewButton = true,
  queue,
  columns,
  rowsHtml,
  emptyCopy,
  tableClassName = "",
  columnWidths = [],
}) => `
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
              <table class="dub-table provider-table settings-directory-table ${tableClassName}">
                ${
                  columnWidths.length === columns.length
                    ? `<colgroup>${columnWidths.map((width) => `<col style="width:${width}">`).join("")}</colgroup>`
                    : ""
                }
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

const renderCoverageDirectory = () => {
  const rows = state.settingsCoverage?.items || [];
  const summary = state.settingsCoverage?.summary || {};
  const meta = state.settingsCoverageMeta || {};
  const areaOptions = meta.delivery_area_options || [];
  const queue = getSettingsRows(rows, (row) =>
    [
      row.store_code,
      row.delivery_area_label,
      row.delivery_area_code,
      row.state_code,
      row.geopolitical_zone_code,
      row.reference_lga_name,
      row.mapping_scope,
      row.resolution_posture,
    ].join(" "),
  );
  return `
    <section class="settings-directory">
      <div class="search-card settings-search">
        <input data-settings-search-input value="${currentSettingsSearch()}" placeholder="Search store, area, state, LGA, or mapping scope" />
        <button class="dub-button dub-button-outline" data-settings-search-submit>Search</button>
        <button class="dub-button dub-button-outline" data-coverage-bootstrap-states>Bootstrap states</button>
        <button class="dub-button dub-button-outline" data-coverage-import-reference>Import geography JSON</button>
      </div>
      <section class="dub-card compact-form-card">
        <div class="dub-card-head">
          <div>
            <p class="dub-card-label">Reference geography refresh</p>
            <h3 class="dub-heading-sm">Paste the exported states/LGAs payload</h3>
          </div>
        </div>
        <p class="muted-copy">Expected shape: <code>{"states":[...],"lgas":[...]}</code>. Use this only for the infrequent geography refresh path, not day-to-day coverage edits.</p>
        <textarea data-coverage-import-payload rows="6" placeholder='{"states":[{"state_code":"LA","state_name":"Lagos","geopolitical_zone_code":"south_west"}],"lgas":[{"state_code":"LA","lga_code":"eti_osa","lga_name":"Eti-Osa"}]}'></textarea>
      </section>
      <section class="dub-card table-card">
        <div class="dub-card-head">
          <div>
            <p class="dub-card-label">Coverage</p>
            <h3 class="dub-heading-sm">Storefront-visible serviceable locations</h3>
          </div>
          <div class="settings-pills">
            <span class="dub-feature-pill">${summary.delivery_area_count || 0} areas</span>
            <span class="dub-feature-pill">${summary.coverage_row_count || 0} stored coverage rows</span>
            <span class="dub-feature-pill">${summary.reference_lga_count || 0} reference LGAs</span>
          </div>
        </div>
        ${
          !meta.has_reference_geography
            ? `<div class="empty-copy">Reference geography has not been ingested yet. Cart Titan is currently exposing canonical delivery areas directly, with optional area-level visibility controls.</div>`
            : ""
        }
        ${
          queue.items.length
            ? `
              <div class="dub-table-wrap">
                <table class="dub-table provider-table">
                  <thead>
                    <tr>
                      <th>Location</th>
                      <th>Mapping</th>
                      <th>Fallback</th>
                      <th>Visible</th>
                      <th>Serviceable</th>
                      <th>Action</th>
                    </tr>
                  </thead>
                  <tbody>
                    ${queue.items
                      .map((row) => {
                        const scopedAreas = areaOptions.filter((option) => option.store_code === row.store_code);
                        return `
                          <tr>
                            <td><strong>${row.reference_lga_name || row.delivery_area_label || row.reference_lga_code}</strong><span>${row.store_code.toUpperCase()} · ${row.state_code}${row.geopolitical_zone_code ? ` · ${titleCase(row.geopolitical_zone_code)}` : ""}</span></td>
                            <td>
                              <strong>${row.delivery_area_label || "Unmapped"}</strong>
                              <span>${titleCase(row.mapping_scope)}</span>
                            </td>
                            <td><span class="status-chip">${titleCase(row.resolution_posture)}</span></td>
                            <td><span class="status-chip">${row.visible ? "Visible" : "Hidden"}</span></td>
                            <td><span class="status-chip">${row.serviceable ? "Serviceable" : "Blocked"}</span></td>
                            <td>
                              <div class="settings-directory-actions">
                                ${
                                  row.reference_lga_code
                                    ? `
                                      <select data-coverage-area-select data-coverage-store="${row.store_code}" data-coverage-lga="${row.reference_lga_code}">
                                        <option value="">Map area</option>
                                        ${scopedAreas
                                          .map(
                                            (option) =>
                                              `<option value="${option.delivery_area_code}" ${option.delivery_area_code === (row.delivery_area_code || "") ? "selected" : ""}>${option.delivery_area_label}</option>`,
                                          )
                                          .join("")}
                                      </select>
                                      <button class="dub-button dub-button-outline compact-btn" data-coverage-map-save data-coverage-store="${row.store_code}" data-coverage-lga="${row.reference_lga_code}">Save map</button>
                                    `
                                    : ""
                                }
                                <button class="dub-button dub-button-outline compact-btn" data-coverage-toggle="visible" data-coverage-store="${row.store_code}" data-coverage-area="${row.delivery_area_code}" data-coverage-lga="${row.reference_lga_code || ""}" data-coverage-next="${row.visible ? "false" : "true"}">${row.visible ? "Hide" : "Show"}</button>
                                <button class="dub-button dub-button-outline compact-btn" data-coverage-toggle="serviceable" data-coverage-store="${row.store_code}" data-coverage-area="${row.delivery_area_code}" data-coverage-lga="${row.reference_lga_code || ""}" data-coverage-next="${row.serviceable ? "false" : "true"}">${row.serviceable ? "Block" : "Enable"}</button>
                              </div>
                            </td>
                          </tr>
                        `;
                      })
                      .join("")}
                  </tbody>
                </table>
              </div>
              <div class="settings-table-footer">${renderSettingsPagination(queue, "data-settings-page-dir")}</div>
            `
            : `
              <div class="empty-copy">${currentSettingsSearch() ? "No coverage rows match this search yet." : "No coverage rows exist yet."}</div>
              <div class="settings-table-footer">${renderSettingsPagination(queue, "data-settings-page-dir")}</div>
            `
        }
      </section>
    </section>
  `;
};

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
    columnWidths: ["40%", "16%", "14%", "14%", "16%"],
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
    [row.state_code, row.geopolitical_zone_code, row.scope_type, row.service_level_code, row.fulfillment_method_code, row.customer_charge_amount, row.store_code].join(" "),
  );
  return renderSettingsDirectoryCard({
    label: "Fallback rules",
    title: "Unresolved-area delivery fallback charges",
    searchPlaceholder: "Search state, zone, service level, store, or charge",
    showNewButton: true,
    newLabel: "New fallback",
    queue,
    columns: ["Scope", "Option", "Charge", "Guard", "History"],
    columnWidths: ["34%", "16%", "14%", "18%", "18%"],
    rowsHtml: queue.items
      .map(
        (row) => `
          <tr class="provider-table-row" data-settings-row-id="${row.id}" tabindex="0" role="button" aria-label="Open ${(row.state_code || row.geopolitical_zone_code)} ${row.service_level_code}">
            <td><strong>${row.scope_type === "zone" ? titleCase(row.geopolitical_zone_code) : row.state_code}</strong><span>${row.store_code.toUpperCase()} · ${titleCase(row.scope_type)}</span></td>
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
    columnWidths: ["22%", "16%", "16%", "28%", "18%"],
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
    columnWidths: ["32%", "12%", "20%", "12%", "24%"],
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

const renderSettingsUsersDirectory = () => {
  const meta = state.settingsUsersMeta || {};
  const roleOptions = meta.role_options || [];
  const rows = getSettingsRows(state.settingsUsers?.items || [], (row) =>
    [row.full_name, row.email, ...(row.role_codes || [])].join(" "),
  );
  const emailFailure = state.settingsLastCreatedUser?.welcome_email?.status === "failed";
  const renderedRows = rows.items
    .map((row) => {
      const roleLabel = (row.role_codes || []).map(userRoleLabel).join(" · ");
      const statusClass =
        row.status === "active" ? "ct-users-pill-active" : row.status === "invited" ? "ct-users-pill-invited" : "ct-users-pill-inactive";
      const statusLabel = row.status === "invited" ? "Invited" : titleCase(row.status);
      return `
        <tr>
          <td>
            <div class="ct-users-name-cell">
              <div class="ct-users-avatar">${escapeHtml(userInitials(row))}</div>
              <div class="ct-users-meta">
                <div class="ct-users-full">${escapeHtml(row.full_name || row.email)}</div>
              </div>
            </div>
          </td>
          <td class="ct-users-email-cell">${escapeHtml(row.email || "")}</td>
          <td>${escapeHtml(roleLabel || "No role")}</td>
          <td><span class="ct-users-pill ${statusClass}">${statusLabel}</span></td>
          <td>${escapeHtml(userRelativeTime(row.last_login_at))}</td>
          <td class="ct-users-actions-cell">
            ${
              row.is_protected_admin
                ? `<div class="ct-users-protected-note">At least one active admin must remain</div>`
                : `
                  <details class="ct-users-actions-menu">
                    <summary class="ct-users-menu-trigger" aria-label="Open row actions">:</summary>
                    <div class="ct-users-menu-panel">
                      <button class="ct-users-menu-item" type="button" disabled>View</button>
                      <button class="ct-users-menu-item" type="button" disabled>${row.status === "inactive" ? "Reactivate" : "Resend invite"}</button>
                    </div>
                  </details>
                `
            }
          </td>
        </tr>
      `;
    })
    .join("");

  return `
    <section class="settings-directory ct-users-shell">
      ${
        emailFailure
          ? `<div class="surface-banner surface-banner-error">User created, but the welcome email could not be sent. Copy the password from the last-created card and resend manually later.</div>`
          : ""
      }
      <div class="ct-users-page-head">
        <div>
          <div class="ct-users-breadcrumb">Settings</div>
          <h2 class="ct-users-title">Users</h2>
          <p class="ct-users-subtitle">Create and manage internal Cart Titan access.</p>
        </div>
        <button class="ct-users-primary-btn" type="button" data-users-open-modal>Create user</button>
      </div>
      ${
        rows.items.length
          ? `
            <div class="ct-users-toolbar">
              <div class="ct-users-search">
                <input type="text" data-settings-search-input placeholder="Search by name or email" value="${escapeHtml(currentSettingsSearch())}" />
              </div>
              <button class="dub-button dub-button-outline" data-settings-search-submit>Search</button>
            </div>
            <section class="ct-users-card">
              <div class="ct-users-table-wrap">
                <table class="ct-users-table">
                  <thead>
                    <tr>
                      <th class="ct-users-name-head">Full name</th>
                      <th class="ct-users-email-head">Email</th>
                      <th>Role</th>
                      <th>Status</th>
                      <th>Last login</th>
                      <th class="ct-users-actions-head">Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    ${renderedRows}
                  </tbody>
                </table>
              </div>
              <div class="settings-table-footer">${renderSettingsPagination(rows, "data-settings-page-dir")}</div>
            </section>
          `
          : `
            <section class="ct-users-empty-card">
              <div class="ct-users-empty-icon">U</div>
              <h3>No users yet</h3>
              <p>${currentSettingsSearch() ? "No users match the current search." : "Create your first Cart Titan user to give someone access to operations."}</p>
              <button class="ct-users-primary-btn" type="button" data-users-open-modal>Create user</button>
              <p class="ct-users-empty-note">Only admins can create and manage internal users.</p>
            </section>
          `
      }
      ${
        state.settingsLastCreatedUser
          ? `
            <section class="dub-card compact-form-card">
              <div class="dub-card-head">
                <div>
                  <p class="dub-card-label">Last created user</p>
                  <h3 class="dub-heading-sm">${escapeHtml(state.settingsLastCreatedUser.full_name || state.settingsLastCreatedUser.name || "Recently created user")}</h3>
                </div>
              </div>
              <div class="settings-provider-grid">
                <div class="settings-provider-field"><span class="settings-provider-label">Email</span>${renderProviderFieldValue(state.settingsLastCreatedUser.email, "No record yet.")}</div>
                <div class="settings-provider-field"><span class="settings-provider-label">Roles</span>${renderProviderFieldValue((state.settingsLastCreatedUser.role_codes || []).map(userRoleLabel).join(" · "), "No roles yet.")}</div>
                <div class="settings-provider-field"><span class="settings-provider-label">Status</span>${renderProviderFieldValue(titleCase(state.settingsLastCreatedUser.status || ""), "No record yet.")}</div>
                <div class="settings-provider-field"><span class="settings-provider-label">Temporary password</span>${renderProviderFieldValue(state.settingsLastCreatedUser.temporary_password, "No password available.")}</div>
              </div>
            </section>
          `
          : ""
      }
      ${
        state.settingsUserModalOpen
          ? `
            <div class="ct-users-modal-overlay">
              <div class="ct-users-modal">
                <div class="ct-users-modal-head">
                  <h3>Create internal user</h3>
                  <p>Create a Cart Titan login for an internal operator. A temporary password will be generated and emailed to them.</p>
                </div>
                <form data-settings-user-form>
                  <div class="ct-users-field-row">
                    <label class="ct-users-field">First name
                      <input name="first_name" value="${escapeHtml(state.settingsUserForm.first_name)}" placeholder="Felix" />
                    </label>
                    <label class="ct-users-field">Last name
                      <input name="last_name" value="${escapeHtml(state.settingsUserForm.last_name)}" placeholder="Aondohemba" />
                    </label>
                  </div>
                  <label class="ct-users-field">Email
                    <input name="email" type="email" value="${escapeHtml(state.settingsUserForm.email)}" placeholder="felix@buybetter.ng" />
                  </label>
                  <div class="ct-users-field">
                    <span class="ct-users-field-label">Roles</span>
                    <div class="ct-users-role-grid">
                      ${roleOptions
                        .map(
                          (option) => `
                            <label class="ct-users-role-option">
                              <input type="checkbox" name="role_codes" value="${option.value}" ${(state.settingsUserForm.role_codes || []).includes(option.value) ? "checked" : ""} />
                              <span>${escapeHtml(option.label)}</span>
                            </label>
                          `,
                        )
                        .join("")}
                    </div>
                  </div>
                  <label class="ct-users-toggle-row">
                    <span>Send welcome email</span>
                    <input type="checkbox" name="send_welcome_email" ${state.settingsUserForm.send_welcome_email ? "checked" : ""} />
                  </label>
                  <label class="ct-users-toggle-row">
                    <span>User can sign in immediately</span>
                    <input type="checkbox" name="is_active" ${state.settingsUserForm.is_active ? "checked" : ""} />
                  </label>
                  ${
                    state.settingsUserGeneratedPassword
                      ? `
                        <div class="ct-users-password-box">
                          <div class="ct-users-password-row">
                            <code>${escapeHtml(state.settingsUserGeneratedPassword)}</code>
                          </div>
                          <p>This password is shown once. Copy it now if you need to share it manually.</p>
                        </div>
                      `
                      : ""
                  }
                  <div class="ct-users-modal-actions">
                    <button class="dub-button dub-button-outline" type="button" data-users-close-modal>Cancel</button>
                    <button class="dub-button dub-button-outline" type="button" data-users-generate-password>Generate password</button>
                    <button class="dub-button dub-button-primary" type="submit" ${state.settingsUserDraftToken ? "" : "disabled"}>Create user and send invite</button>
                  </div>
                </form>
              </div>
            </div>
          `
          : ""
      }
    </section>
  `;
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
          ${canManageSettings() && canEditDraft && !isEditing ? `<button class="dub-button dub-button-outline compact-btn" data-provider-edit>Edit</button>` : ""}
          ${canManageSettings() && canEditDraft && isEditing ? `<button class="dub-button dub-button-outline compact-btn" data-provider-cancel-edit>Cancel edit</button>` : ""}
          ${canManageSettings() && isEditing ? `<button class="dub-button dub-button-primary compact-btn" type="submit" form="provider-settings-form">${isNew ? "Create draft" : "Save changes"}</button>` : ""}
          ${canManageSettings() && !isNew && !isEditing && provider.approval_status === "draft" ? `<button class="dub-button dub-button-outline compact-btn" data-provider-submit-approval="${provider.provider_code}">Submit</button>` : ""}
          ${canApproveProviderSettings() && !isNew && provider.approval_status === "pending_approval" ? `<button class="dub-button dub-button-primary compact-btn" data-provider-approve="${provider.provider_code}">Approve</button>` : ""}
          ${canApproveProviderSettings() && !isNew && provider.approval_status === "pending_approval" ? `<button class="dub-button dub-button-outline compact-btn" data-provider-reject="${provider.provider_code}">Reject</button>` : ""}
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
  const detail =
    state.activeSettingsRecordId === "__new__"
      ? {
          store_code: "uby",
          scope_type: "state",
          state_code: "LA",
          geopolitical_zone_code: "",
          fulfillment_method_code: "delivery",
          service_level_code: "standard",
          customer_charge_amount: "",
          currency_code: "NGN",
          requires_unresolved_area: true,
          source_note: "",
          history_count: 0,
        }
      : state.activeSettingsDetail;
  if (!detail) return "";
  const isEditing = state.activeSettingsMode === "edit" || state.activeSettingsRecordId === "__new__";
  return `
    <aside class="drawer drawer-enter settings-drawer">
      <div class="dub-card-head">
        <div>
          <p class="dub-card-label">${detail.store_code?.toUpperCase()} · ${detail.scope_type === "zone" ? titleCase(detail.geopolitical_zone_code || "zone") : detail.state_code}</p>
          <h3 class="dub-heading-sm">${titleCase(detail.service_level_code)} fallback</h3>
        </div>
        <div class="settings-detail-actions">
          <button class="icon-btn" data-close-settings-drawer>×</button>
          <span class="status-chip">${detail.requires_unresolved_area ? "Unresolved only" : "Unsafe"}</span>
          ${!isEditing ? `<button class="dub-button dub-button-outline compact-btn" data-settings-edit>Edit</button>` : ""}
          ${isEditing && state.activeSettingsRecordId !== "__new__" ? `<button class="dub-button dub-button-outline compact-btn" data-settings-cancel-edit>Cancel edit</button>` : ""}
          ${isEditing ? `<button class="dub-button dub-button-primary compact-btn" type="submit" form="settings-fallback-rule-form">${state.activeSettingsRecordId === "__new__" ? "Create fallback" : "Save changes"}</button>` : ""}
        </div>
      </div>
      <div class="settings-pills">
        <span class="dub-feature-pill">${titleCase(detail.service_level_code)}</span>
        <span class="dub-feature-pill">${titleCase(detail.scope_type)}</span>
        <span class="dub-feature-pill">${detail.history_count} version${Number(detail.history_count) === 1 ? "" : "s"}</span>
      </div>
      <div class="missing-fields-copy">This rule applies only when no canonical delivery area resolves. It must never override a resolved area.</div>
      ${
        isEditing
          ? `
            <form class="settings-form" id="settings-fallback-rule-form" data-settings-form>
              <div class="settings-form-grid">
                <label>Store<input name="store_code" value="${detail.store_code || ""}" ${state.activeSettingsRecordId === "__new__" ? "" : "readonly"} /></label>
                <label>Scope<select name="scope_type">${renderSelectOptions(meta.scope_type_options, detail.scope_type || "state")}</select></label>
                <label>State<input name="state_code" value="${detail.state_code || ""}" ${state.activeSettingsRecordId === "__new__" ? "" : "readonly"} /></label>
                <label>Zone code<input name="geopolitical_zone_code" value="${detail.geopolitical_zone_code || ""}" ${state.activeSettingsRecordId === "__new__" ? "" : "readonly"} /></label>
                <label>Fulfillment type<input name="fulfillment_method_code" value="${detail.fulfillment_method_code || "delivery"}" ${state.activeSettingsRecordId === "__new__" ? "" : "readonly"} /></label>
                <label>Option<select name="service_level_code" ${state.activeSettingsRecordId === "__new__" ? "" : "disabled"}>${renderSelectOptions(meta.service_level_options, detail.service_level_code || "", "Select option")}</select></label>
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
                <div class="settings-provider-field"><span class="settings-provider-label">Scope</span>${renderProviderFieldValue(titleCase(detail.scope_type), "Not set")}</div>
                <div class="settings-provider-field"><span class="settings-provider-label">State</span>${renderProviderFieldValue(detail.state_code, "Not set")}</div>
                <div class="settings-provider-field"><span class="settings-provider-label">Zone</span>${renderProviderFieldValue(detail.geopolitical_zone_code ? titleCase(detail.geopolitical_zone_code) : "", "Not set")}</div>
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
      : state.settingsSection === "coverage"
        ? renderCoverageDirectory()
      : state.settingsSection === "deliveryRules"
        ? renderDeliveryRulesDirectory()
        : state.settingsSection === "fallbackRules"
          ? renderFallbackRulesDirectory()
      : state.settingsSection === "sameDayPolicies"
        ? renderSameDayPoliciesDirectory()
      : state.settingsSection === "users"
        ? renderSettingsUsersDirectory()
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
          : state.settingsSection === "coverage"
            ? "See exactly what Cart Titan currently exposes to checkout, keep visibility separate from serviceability, and prepare the model for future LGA-level geography ingest."
          : state.settingsSection === "deliveryRules"
            ? "Manage the live delivery truth in one place: whether an option is allowed, what it costs now, and the history behind each change."
            : state.settingsSection === "fallbackRules"
              ? "Manage unresolved-area fallback charges explicitly so operators can change fallback behavior without corrupting canonical area rules."
              : state.settingsSection === "sameDayPolicies"
              ? "Manage the shared same-day cutoff and active weekdays in one place so availability policy changes do not require many area edits."
              : state.settingsSection === "users"
                ? "Create internal Cart Titan users without leaving the settings workspace. Access stays locked behind the same admin gate that protects the rest of this page."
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
  const summary = queue.summary || {};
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
        <div class="settings-pills">
          <span class="dub-feature-pill">Explicit ${summary.explicit_area ?? 0}</span>
          <span class="dub-feature-pill">State fallback ${summary.state_fallback ?? 0}</span>
          <span class="dub-feature-pill">Zone fallback ${summary.zone_fallback ?? 0}</span>
          <span class="dub-feature-pill">Unavailable ${summary.unavailable ?? 0}</span>
        </div>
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
            ${mode === "orders" ? `<th><input type="checkbox" data-select-all-orders ${areAllVisibleOrderRowsSelected() ? "checked" : ""} aria-label="Select all visible orders" /></th>` : ""}
            <th>Order</th>
            <th>Customer</th>
            <th>Status</th>
            <th>Fulfillment</th>
            <th>Payment</th>
            <th>Total</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          ${rows
            .map((row) => {
              const readiness = getPrintReadiness(row);
              const readinessPill = mode === "orders" ? renderPrintReadinessPill(row) : "";
              const rowClass = mode === "orders" && readiness.state === "blocked" ? "order-row-print-blocked" : "";
              return `
                <tr class="${rowClass}">
                  ${mode === "orders" ? `<td><input type="checkbox" data-select-order="${row.id}" ${state.selectedOrderIds.has(row.id) ? "checked" : ""} /></td>` : ""}
                  <td><strong>${row.external_order_ref}</strong><span>${row.item_count} item(s)</span></td>
                  <td><strong>${row.customer_name}</strong></td>
                  <td>
                    <div class="table-cell-stack">
                      <span class="status-chip">${titleCase(row.current_status)}</span>
                      ${readinessPill}
                      ${row.is_overdue ? `<span class="status-chip status-chip-overdue">${row.overdue_label || "Overdue"}</span>` : ""}
                    </div>
                    ${readiness.reason ? `<small class="table-cell-copy print-block-reason">${escapeHtml(readiness.reason)}</small>` : ""}
                  </td>
                  <td>
                    <div class="table-cell-stack">
                      <span class="status-chip fulfillment-chip fulfillment-chip-${row.fulfillment_group_code || fulfillmentMethodGroup(row.fulfillment_method_code)}">${escapeHtml(fulfillmentLabel(row))}</span>
                      ${fulfillmentOptionLabel(row) ? `<small class="table-cell-copy">${escapeHtml(fulfillmentOptionLabel(row))}</small>` : ""}
                    </div>
                  </td>
                  <td>
                    <div class="table-cell-stack">
                      <span>${titleCase(row.payment_state)}</span>
                      ${
                        row.verification_status || row.settlement_status
                          ? `<small class="table-cell-copy">${[row.verification_status ? titleCase(row.verification_status) : "", row.settlement_status ? titleCase(row.settlement_status) : ""].filter(Boolean).join(" · ")}</small>`
                          : ""
                      }
                    </div>
                  </td>
                  <td>${money(row.order_total_amount)}</td>
                  <td><button class="dub-button dub-button-outline compact-btn" data-open-order="${row.id}">Open</button></td>
                </tr>
              `;
            })
            .join("")}
        </tbody>
      </table>
      </div>
    </section>
  `;
};

const renderFulfillmentDrawerCard = (detail) => {
  const label = fulfillmentLabel(detail);
  const option = fulfillmentOptionLabel(detail);
  const destination = fulfillmentDestinationLabel(detail);
  const deliveryAddress = deliveryAddressLabel(detail);
  const group = fulfillmentMethodGroup(detail.fulfillment_method_code);
  const mappingOptions = state.deliveryMappingOptions?.items || [];
  const showMappingForm = group === "delivery" && can("order.reconciliation.retry") && needsDeliveryMapping(detail);
  const selectedAreaCode = detail.delivery_area_code || mappingOptions[0]?.delivery_area_code || "";
  const selectedArea = mappingOptions.find((item) => item.delivery_area_code === selectedAreaCode) || mappingOptions[0] || null;
  const selectedCoverageCode = detail.coverage_code || selectedArea?.coverage_code || "";
  const coverageOptions = Array.from(new Map(mappingOptions.map((item) => [item.coverage_code, item.coverage_label])).entries());
  return `
    <section class="order-detail-card">
      <div class="order-detail-card-head">
        <div class="order-detail-title-row">
          <span class="order-detail-icon order-detail-icon-green">◎</span>
          <h3>Fulfillment</h3>
        </div>
      </div>
      <div class="ct-detail-rows">
        <div class="ct-detail-row">
          <span>Fulfillment path</span>
          <strong>${escapeHtml(label)}</strong>
        </div>
        <div class="ct-detail-row">
          <span>${group === "delivery" ? "Delivery option" : "Collection option"}</span>
          <strong>${escapeHtml(option || "Not captured yet")}</strong>
        </div>
        <div class="ct-detail-row">
          <span>${group === "delivery" ? "Coverage area" : "Pickup point"}</span>
          <strong>${escapeHtml(destination || "Not captured yet")}</strong>
        </div>
        ${
          group === "delivery"
            ? `
              <div class="ct-detail-row">
                <span>Delivery address</span>
                <strong>${escapeHtml(deliveryAddress || "Not captured on this order yet")}</strong>
              </div>
            `
            : ""
        }
        ${
          group === "delivery" && (detail.delivery_area_label || detail.delivery_area_code)
            ? `
              <div class="ct-detail-row">
                <span>Coverage code</span>
                <strong>${escapeHtml(detail.coverage_code || "Not captured yet")}</strong>
              </div>
            `
            : ""
        }
      </div>
      ${
        showMappingForm
          ? `
            <div class="ct-detail-note amber">
              <strong>Delivery mapping required</strong>
              <span>${escapeHtml([detail.delivery_area_code ? "" : "Area code missing", detail.state_code ? "" : "State code missing", detail.coverage_code ? "" : "Coverage code missing"].filter(Boolean).join(" · "))}</span>
            </div>
            <form class="detail-form-grid order-detail-mapping-form" data-delivery-mapping-form>
              <label>Delivery area code
                <select name="delivery_area_code" data-delivery-area-select required ${mappingOptions.length ? "" : "disabled"}>
                  ${
                    mappingOptions.length
                      ? mappingOptions
                          .map(
                            (item) => `
                              <option value="${escapeHtml(item.delivery_area_code)}" data-coverage-code="${escapeHtml(item.coverage_code)}" ${selectedAttr(selectedAreaCode, item.delivery_area_code)}>
                                ${escapeHtml(item.delivery_area_label)} · ${escapeHtml(item.delivery_area_code)} · ${escapeHtml(item.state_code)}
                              </option>
                            `,
                          )
                          .join("")
                      : `<option value="">No active delivery areas available</option>`
                  }
                </select>
              </label>
              <label>Coverage code
                <select name="coverage_code" required ${coverageOptions.length ? "" : "disabled"}>
                  ${
                    coverageOptions.length
                      ? coverageOptions
                          .map(
                            ([value, label]) => `
                              <option value="${escapeHtml(value)}" ${selectedAttr(selectedCoverageCode, value)}>${escapeHtml(label)} · ${escapeHtml(value)}</option>
                            `,
                          )
                          .join("")
                      : `<option value="">No coverage codes available</option>`
                  }
                </select>
              </label>
              <label class="detail-form-span">Internal note
                <textarea name="note" rows="2" maxlength="500">Delivery area mapping corrected by customer service.</textarea>
              </label>
              <div class="detail-form-actions detail-form-actions-span">
                <button class="dub-button" type="submit" ${mappingOptions.length ? "" : "disabled"}>Save mapping</button>
              </div>
            </form>
          `
          : ""
      }
    </section>
  `;
};

const workflowRailStages = (detail) => {
  const pickupLike = fulfillmentMethodGroup(detail?.fulfillment_method_code) !== "delivery";
  return [
    { key: "needs_printing", label: "Needs Printing" },
    { key: "ready_to_pack", label: "Ready To Pack" },
    { key: "picked", label: "Picked" },
    { key: "ready", label: "Ready" },
    { key: "in_progress", label: pickupLike ? "Pickup Ready" : "Handover" },
    { key: pickupLike ? "pickup_completed" : "delivered", label: pickupLike ? "Collected" : "Delivered" },
  ];
};

const workflowRailIndex = (detail, stages) => {
  const status = String(detail?.current_status || "").trim().toLowerCase();
  if (status === "delivered" && stages.some((stage) => stage.key === "pickup_completed")) return stages.length - 1;
  const directIndex = stages.findIndex((stage) => stage.key === status);
  if (directIndex >= 0) return directIndex;
  if (status === "delivery_exception") {
    return stages.findIndex((stage) => stage.key === "in_progress");
  }
  if (status === "finance_review") {
    return stages.findIndex((stage) => stage.key === "ready");
  }
  return 0;
};

const workflowRailFlag = (detail) => {
  if (detail.current_status === "finance_review") {
    return "Finance-sensitive review is holding this order outside the normal ops lane.";
  }
  if (detail.current_status === "delivery_exception") {
    return "Delivery is blocked by an active field issue. Resolve the exception, then continue the route.";
  }
  return "";
};

const renderWorkflowDrawerCard = (detail) => {
  const stages = workflowRailStages(detail);
  const currentIndex = workflowRailIndex(detail, stages);
  const flag = workflowRailFlag(detail);
  const canOverride = canOverrideOrderStatus() && renderOverrideOptions(detail.current_status);
  return `
    <section class="order-detail-card">
      <div class="order-detail-card-head">
        <div class="order-detail-title-row">
          <span class="order-detail-icon order-detail-icon-amber">◉</span>
          <h3>Workflow state</h3>
        </div>
        ${
          canOverride
            ? `
              <details class="order-detail-inline-menu">
                <summary class="backward-btn">Move backward</summary>
                <div class="order-detail-inline-menu-panel">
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
      <div class="ct-rail" aria-label="Order workflow progress">
        ${stages
          .map((stage, index) => {
            const tone = index < currentIndex ? "done" : index === currentIndex ? "current" : "";
            return `
              <div class="ct-rail-node ${tone}">
                <span class="ct-rail-line"></span>
                <span class="ct-rail-dot"></span>
                <span class="ct-rail-label">${stage.label}</span>
              </div>
            `;
          })
          .join("")}
      </div>
      ${flag ? `<div class="ct-rail-flagged">${escapeHtml(flag)}</div>` : ""}
    </section>
  `;
};

const renderItemsDrawerCard = (detail, lineSubtotal) => {
  const deliveryCharge = detail.checkout_delivery_charge_amount || 0;
  return `
    <section class="order-detail-card">
      <div class="order-detail-card-head">
        <div class="order-detail-title-row">
          <span class="order-detail-icon order-detail-icon-purple">□</span>
          <h3>Items</h3>
        </div>
        <span class="card-title-count">${detail.lines.length} item${detail.lines.length === 1 ? "" : "s"}</span>
      </div>
      <div class="ct-item-list">
        ${detail.lines
          .map(
            (line) => `
              <div class="ct-item-row">
                <div>
                  <div class="ct-item-name">${escapeHtml(line.product_name_snapshot || line.sku || line.id || "Item")}</div>
                  <div class="ct-item-variant">${escapeHtml(line.variant_name_snapshot || "No variant captured")}</div>
                </div>
                <div class="ct-item-metrics">
                  <span class="ct-item-qty">Qty ${escapeHtml(line.quantity_ordered)}</span>
                  <span class="ct-item-total">${money(line.line_total_amount)}</span>
                </div>
              </div>
            `,
          )
          .join("")}
      </div>
      <div class="ct-subtotal-row">
        <span>Items subtotal</span>
        <strong>${money(lineSubtotal)}</strong>
      </div>
      <div class="ct-subtotal-row">
        <span>Delivery charge</span>
        <strong>${money(deliveryCharge)}</strong>
      </div>
      <div class="ct-subtotal-row is-grand">
        <span>Order total</span>
        <strong>${money(detail.order_total_amount)}</strong>
      </div>
    </section>
  `;
};

const renderPaymentEvidenceCard = (detail, latestPayment) => {
  return `
    <section class="order-detail-card">
      <div class="order-detail-card-head">
        <div class="order-detail-title-row">
          <span class="order-detail-icon order-detail-icon-amber">▣</span>
          <h3>Payment evidence</h3>
        </div>
      </div>
      ${
        latestPayment
          ? `
            <div class="ct-evidence-grid">
              <article class="ct-evidence-tile">
                <span class="ct-evidence-key">Provider</span>
                <strong>${escapeHtml(titleCase(latestPayment.payment_provider_code || "manual review"))}</strong>
              </article>
              <article class="ct-evidence-tile">
                <span class="ct-evidence-key">Verification</span>
                <strong>${escapeHtml(titleCase(latestPayment.verification_status || "verified"))}</strong>
              </article>
              <article class="ct-evidence-tile">
                <span class="ct-evidence-key">Payment state</span>
                <strong>${escapeHtml(titleCase(latestPayment.payment_status || detail.payment_state || "unknown"))}</strong>
              </article>
              <article class="ct-evidence-tile">
                <span class="ct-evidence-key">Settlement</span>
                <strong>${escapeHtml(titleCase(latestPayment.settlement_status || "not_captured_yet"))}</strong>
              </article>
              <article class="ct-evidence-tile">
                <span class="ct-evidence-key">Reference</span>
                <strong class="ct-mono">${escapeHtml(latestPayment.provider_transaction_ref || "No reference captured")}</strong>
              </article>
              <article class="ct-evidence-tile">
                <span class="ct-evidence-key">Captured amount</span>
                <strong>${money(latestPayment.amount_captured || detail.order_total_amount)}</strong>
              </article>
            </div>
          `
          : `
            <div class="ct-detail-note">
              <strong>No payment evidence captured yet</strong>
              <span>Use the finance tools in the top-right menu only if Ymir or the payment relay has not yet written the payment truth.</span>
            </div>
          `
      }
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
  return "Refund target is verified. Finance can record the refund effect from this order detail page.";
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
  const laneState =
    detail.current_status === "finance_review" ? "Finance is actively holding this order." : "No active finance hold is open on this order.";
  const actionHint = caseId
    ? "Use the top-right action menu for payment review, refund effect, and finance notes on the open case."
    : "Finance actions stay in the top-right action menu when a payment exception, settlement issue, or refund case exists.";
  return `
    <section class="order-detail-card">
      <div class="order-detail-card-head">
        <div class="order-detail-title-row">
          <span class="order-detail-icon order-detail-icon-orange">◔</span>
          <h3>Finance review</h3>
        </div>
      </div>
      <div class="order-detail-copy-stack">
        <strong>${escapeHtml(laneState)}</strong>
        <span>${escapeHtml(financeRefundReadinessCopy(detail))}</span>
      </div>
      <p class="ct-finance-note">${escapeHtml(actionHint)}</p>
      ${caseId ? `<div class="ct-detail-note"><strong>Open finance case</strong><span>This order already has a finance-relevant case open and is visible only to finance and admin roles.</span></div>` : ""}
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
    <div class="ct-audit-list">
      ${timeline
        .map((event) => {
          const title = timelineEventLabels[event.event_type] || titleCase(event.event_type);
          const actor = getTimelineActor(event);
          const when = formatDateTime(getTimelineOccurredAt(event));
          const transition =
            event.from_status && event.to_status
              ? `<span class="audit-transition">${titleCase(event.from_status)} → ${titleCase(event.to_status)}</span>`
              : "";
          const note = event.note ? `<p class="audit-note">${event.note}</p>` : "";
          return `
            <article class="ct-audit-item">
              <span class="ct-audit-dot"></span>
              <div>
                <div class="ct-audit-label">${title}</div>
                <div class="ct-audit-meta">${actor} · ${when}${transition ? ` · ${transition}` : ""}</div>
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
  if (isStorePickupDetail(detail)) {
    const canSendPickupEmail = detail.current_status === "ready" && can("pickup.notification.send");
    const canMarkCollected = detail.current_status === "ready" && can("pickup.collection.record");
    return `
      <section class="order-detail-card">
        <div class="order-detail-card-head">
          <div class="order-detail-title-row">
            <span class="order-detail-icon order-detail-icon-green">↗</span>
            <h3>Pickup collection</h3>
          </div>
        </div>
        <div class="ct-detail-rows">
          <div class="ct-detail-row">
            <span>Pickup point</span>
            <strong>${escapeHtml(detail.pickup_location_label || detail.route_name || "Store pickup")}</strong>
          </div>
          <div class="ct-detail-row">
            <span>Collection state</span>
            <strong>${detail.current_status === "ready" ? "Ready for customer collection" : "Pickup route active"}</strong>
          </div>
        </div>
        ${
          canSendPickupEmail
            ? `
              <form class="detail-form-grid" data-pickup-notification-form>
                <label>Pickup note
                  <input name="note" placeholder="Pickup ready for collection at ${escapeHtml(detail.pickup_location_label || detail.route_name || "store")}" />
                </label>
                <div class="detail-form-actions detail-form-actions-span">
                  <button class="dub-button dub-button-outline" type="submit">Send pickup email</button>
                </div>
              </form>
            `
            : ""
        }
        ${
          canMarkCollected
            ? `
              <div class="detail-form-actions">
                <button class="dub-button dub-button-primary" data-action="pickup-complete">Complete pickup</button>
              </div>
            `
            : ""
        }
      </section>
    `;
  }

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
            <div class="ct-detail-rows">
              <div class="ct-detail-row">
                <span>Provider</span>
                <strong>${escapeHtml(latestAssignment.provider_name || titleCase(latestAssignment.provider_code))}</strong>
              </div>
              <div class="ct-detail-row">
                <span>Mode</span>
                <strong>${escapeHtml(renderProviderModeBadge(selectedProvider))}</strong>
              </div>
              <div class="ct-detail-row">
                <span>Estimated cost</span>
                <strong>${latestAssignment.estimated_delivery_cost_amount ? money(latestAssignment.estimated_delivery_cost_amount) : "No estimate yet"}</strong>
              </div>
              <div class="ct-detail-row">
                <span>Final cost</span>
                <strong>${latestAssignment.actual_delivery_cost_amount ? money(latestAssignment.actual_delivery_cost_amount) : "Not recorded yet"}</strong>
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
                                ${item.provider_name} · ${escapeHtml(renderProviderModeBadge(item))}
                              </option>
                            `,
                          )
                          .join("")
                      : `<option value="">No approved providers available</option>`
                  }
                </select>
              </label>
              <label>Internal delivery estimate
                <input name="estimated_delivery_cost_amount" type="number" min="0" step="0.01" placeholder="3200.00" />
              </label>
              <label class="detail-form-span">Provider instruction
                <input name="note" placeholder="Instruction visible to this provider after handover" />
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
                <input name="note" placeholder="Bag handed to provider and customer dispatch update queued" />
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
      <p class="muted order-detail-footnote">Starting delivery automatically queues the delivery-side customer dispatch update for provider-delivery routes.</p>
    </section>
  `;
};

const renderSlipWorkspace = (detail) => {
  if (!can("print_batch.create")) return "";
  const printCount = detail.print_batch_ids?.length || 0;
  const readiness = getPrintReadiness(detail);
  const latestPrintEvent = getLatestSlipPrintEvent(state.activeTimeline);
  return `
    <section class="order-detail-card">
      <div class="order-detail-card-head">
        <div class="order-detail-title-row">
          <span class="order-detail-icon order-detail-icon-blue">◫</span>
          <h3>Packing slip</h3>
        </div>
      </div>
      <div class="ct-detail-rows">
        <div class="ct-detail-row ct-detail-row-print-${readiness.state}">
          <span>Slip status</span>
          <strong>${escapeHtml(readiness.state === "printed" ? `Printed ${printCount} time${printCount === 1 ? "" : "s"}` : readiness.label)}</strong>
        </div>
        <div class="ct-detail-row">
          <span>Last print</span>
          <strong>${latestPrintEvent ? formatDateTime(getTimelineOccurredAt(latestPrintEvent)) : readiness.state === "blocked" ? "Printing is blocked until the issue below is resolved." : "Use the top-right actions menu to print the first slip."}</strong>
        </div>
      </div>
      ${readiness.reason ? `<div class="ct-detail-note ct-detail-note-print-blocked"><strong>Printing blocked</strong><span>${escapeHtml(readiness.reason)}</span></div>` : ""}
    </section>
  `;
};

const renderCustomerCommsSection = () => {
  const comms = state.activeCustomerComms;
  if (!comms) {
    return `
      <section class="order-detail-card">
        <div class="order-detail-card-head">
          <div class="order-detail-title-row">
            <span class="order-detail-icon order-detail-icon-blue">◌</span>
            <h3>Customer comms</h3>
          </div>
        </div>
        <div class="ct-detail-note">
          <strong>Loading customer comms</strong>
          <span>Checking Ymir for live customer-facing email history on this order.</span>
        </div>
      </section>
    `;
  }

  const isAvailable = comms.status === "available";
  const summary = isAvailable ? comms.summary || emptyCustomerCommsState().summary : null;
  const latestItem = isAvailable ? comms.items?.[0] || null : null;
  const stats = isAvailable
    ? {
        sent: summary.sent,
        retryable: summary.retryable || summary.failed || 0,
        inFlight: (summary.pending || 0) + (summary.processing || 0),
        latestStatus: latestItem ? titleCase(latestItem.status) : "No activity",
      }
    : {
        sent: "Unavailable",
        retryable: "Unavailable",
        inFlight: "Unavailable",
        latestStatus: "Bridge unavailable",
      };
  const header = `
    <div class="order-detail-card-head">
      <div class="order-detail-title-row">
        <span class="order-detail-icon order-detail-icon-blue">◌</span>
        <h3>Customer comms</h3>
      </div>
      ${state.activeDetail ? `<button class="dub-button dub-button-outline compact-btn" data-open-customer-comms-page="${escapeHtml(state.activeDetail.id)}">Open message page</button>` : ""}
    </div>
    <div class="ct-comms-stats">
      <div class="ct-comms-stat"><b>${escapeHtml(stats.sent)}</b>Delivered</div>
      <div class="ct-comms-stat"><b>${escapeHtml(stats.retryable)}</b>Needs retry</div>
      <div class="ct-comms-stat"><b>${escapeHtml(stats.inFlight)}</b>In flight</div>
      <div class="ct-comms-stat"><b>${escapeHtml(stats.latestStatus)}</b>Latest status</div>
    </div>
    ${
      comms.source_ref
        ? `<p class="muted order-detail-footnote"><span class="ct-mono">Ymir source ref: ${escapeHtml(comms.source_ref)}</span></p>`
        : ""
    }
  `;

  if (!isAvailable) {
    return `
      <section class="order-detail-card">
        ${header}
        <div class="ct-detail-note">
          <strong>Unavailable right now</strong>
          <span>${escapeHtml(comms.unavailable_reason || "Customer comms are temporarily unavailable from Ymir.")}</span>
        </div>
      </section>
    `;
  }

  if (!comms.items?.length) {
    return `
      <section class="order-detail-card">
        ${header}
        <div class="ct-detail-note">
          <strong>No emails recorded yet</strong>
          <span>Ymir has no persisted email notifications for this order at the moment.</span>
        </div>
      </section>
    `;
  }

  return `
    <section class="order-detail-card">
      ${header}
      <article class="ct-email-card">
        <div class="ct-email-top">
          <span>${escapeHtml(latestItem.event_label || titleCase(latestItem.event_type))}</span>
          <span>${escapeHtml(titleCase(latestItem.status))}</span>
        </div>
        <div class="muted">${escapeHtml(latestItem.subject || "No subject captured")}</div>
        <div class="muted">${escapeHtml(latestItem.recipient_email || comms.customer_email || "No recipient email")}</div>
      </article>
      <div class="ct-detail-rows">
        <div class="ct-detail-row">
          <span>Attempts</span>
          <strong>${escapeHtml(latestItem.attempt_count)} / ${escapeHtml(latestItem.max_attempts)}</strong>
        </div>
        <div class="ct-detail-row">
          <span>Last attempt</span>
          <strong>${escapeHtml(formatDateTime(latestItem.last_attempted_at || latestItem.created_at))}</strong>
        </div>
        ${
          latestItem.next_attempt_at
            ? `
              <div class="ct-detail-row">
                <span>Next automatic retry</span>
                <strong>${escapeHtml(formatDateTime(latestItem.next_attempt_at))}</strong>
              </div>
            `
            : ""
        }
      </div>
      ${
        latestItem.failure_reason
          ? `
            <div class="ct-detail-note">
              <strong>Last failure</strong>
              <span>${escapeHtml(latestItem.failure_reason)}</span>
            </div>
          `
          : ""
      }
      ${
        latestItem.can_retry
          ? `
            <div class="detail-form-actions">
              <button class="dub-button dub-button-outline" data-retry-customer-comm="${escapeHtml(latestItem.notification_id)}">Retry email</button>
            </div>
          `
          : ""
      }
      ${comms.items.length > 1 ? `<p class="muted order-detail-footnote">Open the message page to inspect the full notification history for this order.</p>` : ""}
    </section>
  `;
};

const renderFeedbackStars = (value) => {
  const rating = Number(value || 0);
  if (!rating) return "-";
  return "★".repeat(Math.max(0, Math.min(5, rating))) + "☆".repeat(Math.max(0, 5 - rating));
};

const renderOrderFeedbackSection = (detail) => {
  const feedback = detail.feedback || {};
  const request = feedback.request || null;
  const response = feedback.response || null;
  const media = feedback.media || [];

  if (!request) {
    return `
      <section class="order-detail-card">
        <div class="order-detail-card-head">
          <div class="order-detail-title-row">
            <span class="order-detail-icon order-detail-icon-blue">◌</span>
            <h3>Order feedback</h3>
          </div>
          <button class="dub-button dub-button-outline compact-btn" data-action="create-feedback-link">Create link</button>
        </div>
        <div class="ct-detail-note">
          <strong>No order feedback link yet</strong>
          <span>Create one manually, or let Cart Titan request it automatically after delivery or pickup completion.</span>
        </div>
      </section>
    `;
  }

  const statusTone = request.status === "submitted" ? "teal" : request.status === "expired" || request.status === "send_failed" ? "coral" : "";
  return `
    <section class="order-detail-card">
      <div class="order-detail-card-head">
        <div class="order-detail-title-row">
          <span class="order-detail-icon order-detail-icon-blue">◌</span>
          <h3>Order feedback</h3>
        </div>
        <span class="order-feedback-status ${statusTone}">${escapeHtml(titleCase(request.status))}</span>
      </div>
      <div class="ct-comms-stats">
        <div class="ct-comms-stat"><b>${escapeHtml(formatDateTime(request.sent_at))}</b>Sent</div>
        <div class="ct-comms-stat"><b>${escapeHtml(formatDateTime(request.opened_at))}</b>Opened</div>
        <div class="ct-comms-stat"><b>${escapeHtml(formatDateTime(request.submitted_at))}</b>Submitted</div>
        <div class="ct-comms-stat"><b>${escapeHtml(formatDateTime(request.expires_at))}</b>Expires</div>
      </div>
      ${
        response
          ? `
            <div class="order-feedback-rating-row">
              <span>Overall</span>
              <strong>${escapeHtml(renderFeedbackStars(response.overall_rating))}</strong>
            </div>
            <div class="order-feedback-mini-grid">
              <span>Delivery ${escapeHtml(renderFeedbackStars(response.delivery_rating))}</span>
              <span>Quality ${escapeHtml(renderFeedbackStars(response.order_quality_rating))}</span>
              <span>Packaging ${escapeHtml(renderFeedbackStars(response.packaging_rating))}</span>
              <span>Accuracy ${escapeHtml(renderFeedbackStars(response.item_accuracy_rating))}</span>
            </div>
            ${response.issue_category ? `<div class="ct-detail-note coral"><strong>Issue</strong><span>${escapeHtml(response.issue_category)}</span></div>` : ""}
            ${response.comments ? `<div class="order-feedback-comment">${escapeHtml(response.comments)}</div>` : ""}
            ${
              media.length
                ? `
                  <div class="order-feedback-media-list">
                    <div class="order-feedback-media-head">${escapeHtml(media.length)} attachment${media.length === 1 ? "" : "s"}</div>
                    ${media
                      .map(
                        (item) => `
                          <a href="${escapeHtml(item.storage_url)}" target="_blank" rel="noreferrer">
                            <span>${escapeHtml(item.file_name || titleCase(item.media_kind))}</span>
                            <strong>${escapeHtml(titleCase(item.media_kind))}</strong>
                          </a>
                        `,
                      )
                      .join("")}
                  </div>
                `
                : ""
            }
          `
          : `<div class="ct-detail-note"><strong>Waiting for submission</strong><span>The feedback link has been generated but the customer has not submitted it yet.</span></div>`
      }
      <div class="detail-form-actions">
        <button class="dub-button dub-button-outline" data-copy-feedback-link="${escapeHtml(request.public_url)}">Copy link</button>
        <button class="dub-button dub-button-outline" data-action="create-feedback-link">Create new link</button>
      </div>
    </section>
  `;
};

const renderCustomerCommsPage = () => {
  const detail = state.customerCommsPageDetail;
  const comms = state.customerCommsPageData;
  if (!state.customerCommsPageOrderId) {
    return renderStaticPage(
      "Customer messages",
      "Open an order detail page first, then jump into the full message history for that order.",
    );
  }
  if (!detail || !comms) {
    return `
      ${renderTopHero({
        chips: [
          { label: "Customer comms", tone: "dub-pill-green" },
          { label: "Message history", tone: "dub-pill-violet" },
        ],
        title: "Customer message history",
        titleClass: "dub-display-wide",
        copy: "Loading the latest customer-facing message log for this order.",
        actions: `<button class="dub-button dub-button-outline" data-page="orders">Back to orders</button>`,
      })}
      <section class="dub-card empty-surface">
        <strong>Loading message history</strong>
        <p>Fetching the latest customer communication records from Cart Titan.</p>
      </section>
    `;
  }

  const isAvailable = comms.status === "available";
  const latestItem = isAvailable ? comms.items?.[0] || null : null;
  const summary = isAvailable ? comms.summary || emptyCustomerCommsState().summary : null;
  const replayResult = state.customerCommsReplayResult;
  const summaryCards = (isAvailable
    ? [
        ["Delivered", summary.sent],
        ["Needs retry", summary.retryable || summary.failed || 0],
        ["In flight", (summary.pending || 0) + (summary.processing || 0)],
        ["Latest status", latestItem ? titleCase(latestItem.status) : "No activity"],
      ]
    : [
        ["Delivered", "Unavailable"],
        ["Needs retry", "Unavailable"],
        ["In flight", "Unavailable"],
        ["Latest status", "Bridge unavailable"],
      ])
    .map(
      ([label, value]) => `
        <article class="order-detail-stat-card">
          <span class="order-detail-stat-label">${escapeHtml(label)}</span>
          <strong>${escapeHtml(value)}</strong>
        </article>
      `,
    )
    .join("");

  const itemsHtml =
    comms.items?.length
      ? comms.items
          .map(
            (item) => `
              <article class="customer-comm-card customer-comm-card-page">
                <div class="customer-comm-head">
                  <div>
                    <strong>${escapeHtml(item.event_label || titleCase(item.event_type))}</strong>
                    <p>${escapeHtml(item.subject || "No subject captured")} · ${escapeHtml(item.recipient_email || comms.customer_email || "No recipient email")}</p>
                  </div>
                  <span class="status-chip">${escapeHtml(titleCase(item.status))}</span>
                </div>
                <div class="line-row">
                  <span>Attempts</span>
                  <strong>${escapeHtml(item.attempt_count)} / ${escapeHtml(item.max_attempts)}</strong>
                </div>
                <div class="line-row">
                  <span>Last attempt</span>
                  <strong>${escapeHtml(formatDateTime(item.last_attempted_at || item.created_at))}</strong>
                </div>
                ${
                  item.failure_reason
                    ? `
                      <div class="order-detail-inline-panel order-detail-inline-panel-stack customer-comm-failure">
                        <strong>Last failure</strong>
                        <span>${escapeHtml(item.failure_reason)}</span>
                      </div>
                    `
                    : ""
                }
                ${
                  item.can_retry
                    ? `
                      <div class="detail-form-actions">
                        <button class="dub-button dub-button-outline" data-retry-customer-comm="${escapeHtml(item.notification_id)}">Retry email</button>
                      </div>
                    `
                    : ""
                }
              </article>
            `,
          )
          .join("")
      : `
        <div class="order-detail-inline-panel order-detail-inline-panel-stack">
          <strong>No emails recorded yet</strong>
          <span>Cart Titan has no customer-facing notification history for this order yet.</span>
        </div>
      `;

  return `
    ${renderTopHero({
      chips: [
        { label: "Customer comms", tone: "dub-pill-green" },
        { label: detail.external_order_ref, tone: "dub-pill-violet" },
      ],
      title: `${detail.customer_name_snapshot} message history`,
      titleClass: "dub-display-wide",
      copy: "A dedicated page for customer-facing notifications, retries, and message delivery context on this order.",
      actions: `
        <button class="dub-button dub-button-outline" data-page="orders">Back to orders</button>
        <button class="dub-button dub-button-outline" data-replay-customer-comms>Replay missing email</button>
        <button class="dub-button dub-button-primary" data-open-order="${detail.id}">Open order detail</button>
      `,
    })}
    <section class="dub-main-grid customer-comms-page-grid">
      <article class="dub-card">
        <div class="dub-card-head">
          <div>
            <p class="dub-card-label">Order context</p>
            <h3 class="dub-heading-sm">${detail.external_order_ref}</h3>
          </div>
          <span class="status-chip">${titleCase(detail.current_status)}</span>
        </div>
        <div class="settings-provider-grid">
          <div class="settings-provider-field"><span class="settings-provider-label">Customer</span>${renderProviderFieldValue(detail.customer_name_snapshot, "Not set")}</div>
          <div class="settings-provider-field"><span class="settings-provider-label">Recipient</span>${renderProviderFieldValue(comms.customer_email || detail.customer_ref, "No email captured")}</div>
          <div class="settings-provider-field"><span class="settings-provider-label">Route</span>${renderProviderFieldValue(detail.route_name || detail.route_code, "Not set")}</div>
          <div class="settings-provider-field"><span class="settings-provider-label">Cart Titan ID</span>${renderProviderFieldValue(detail.id, "Not set")}</div>
        </div>
      </article>
      <article class="dub-card">
        <div class="dub-card-head">
          <div>
            <p class="dub-card-label">Message summary</p>
            <h3 class="dub-heading-sm">Delivery history</h3>
          </div>
        </div>
        <div class="order-detail-stat-grid">${summaryCards}</div>
        ${
          comms.source_ref
            ? `<div class="detail-system-copy"><strong>Source ref</strong><span class="dub-mono">${escapeHtml(comms.source_ref)}</span></div>`
            : ""
        }
        ${
          comms.status !== "available"
            ? `
              <div class="order-detail-inline-panel order-detail-inline-panel-stack">
                <strong>Unavailable right now</strong>
                <span>${escapeHtml(comms.unavailable_reason || "Customer communications are temporarily unavailable.")}</span>
              </div>
            `
            : ""
        }
        ${
          replayResult
            ? `
              <div class="order-detail-inline-panel order-detail-inline-panel-stack">
                <strong>Replay ${escapeHtml(titleCase(replayResult.status || "queued"))}</strong>
                <span>${escapeHtml(replayResult.reason || replayResult.event_type || "Ymir replay has been requested for this order.")}</span>
              </div>
            `
            : ""
        }
      </article>
    </section>
    <section class="dub-card customer-comms-page-card">
      <div class="dub-card-head">
        <div>
          <p class="dub-card-label">Customer messages</p>
          <h3 class="dub-heading-sm">Recorded notifications</h3>
        </div>
      </div>
      <div class="customer-comm-list customer-comm-list-page">${itemsHtml}</div>
    </section>
  `;
};

const renderOrderMenuAction = ({ action, label, description, icon, caseId }) => {
  const caseAttr = caseId ? ` data-case-id="${escapeHtml(caseId)}"` : "";
  return `
    <button class="order-detail-menu-item order-detail-menu-action" data-action="${escapeHtml(action)}"${caseAttr}>
      <span class="order-detail-menu-icon">${escapeHtml(icon)}</span>
      <span class="order-detail-menu-text">
        <strong>${escapeHtml(label)}</strong>
        <span>${escapeHtml(description)}</span>
      </span>
    </button>
  `;
};

const renderOrderDetailPage = () => {
  const detail = state.activeDetail;
  if (!detail) return "";
  const caseId = detail.resolutions?.[0]?.id;
  const canFinance = can("payment_verification.review") || can("refund.approve");
  const latestPayment = detail.payment_snapshots?.[0] || null;
  const showManualReview = canFinanceLane() && needsManualFinancePaymentReview(detail);
  const printCount = detail.print_batch_ids?.length || 0;
  const printReadiness = getPrintReadiness(detail);
  const printDisabled = printReadiness.state === "blocked";
  const printButtonAttrs = printDisabled ? `disabled aria-disabled="true" title="${escapeHtml(printReadiness.reason)}"` : "";
  const workflowActions = [
    detail.current_status === "ready_to_pack" && can("order.pack.mark")
      ? renderOrderMenuAction({
          action: "mark-picked",
          label: "Mark picked",
          description: "Move this ready-to-pack order into the picked lane.",
          icon: "✓",
        })
      : "",
    detail.current_status === "picked" && can("qc.perform")
      ? renderOrderMenuAction({
          action: "mark-ready",
          label: "Mark ready",
          description: "Confirm QC passed and move the order to ready.",
          icon: "✓",
        })
      : "",
    detail.current_status === "picked" && can("qc.perform")
      ? renderOrderMenuAction({
          action: "rework",
          label: "Return for rework",
          description: "Send the order back when QC finds a packing issue.",
          icon: "↶",
        })
      : "",
  ].filter(Boolean);
  const secondaryActions = [
    can("resolution.case.create")
      ? renderOrderMenuAction({
          action: "cancel-case",
          label: "Open cancellation case",
          description: "Create a resolution case instead of directly cancelling the order.",
          icon: "!",
        })
      : "",
    canFinanceLane() && detail.current_status !== "finance_review"
      ? renderOrderMenuAction({
          action: "send-finance-review",
          label: "Send to finance review",
          description: "Move the order into the finance review lane.",
          icon: "₦",
        })
      : "",
    caseId && canFinance
      ? `${renderOrderMenuAction({
          action: "approve-case",
          label: "Approve case",
          description: "Approve the active resolution case for this order.",
          icon: "✓",
          caseId,
        })}${renderOrderMenuAction({
          action: "refund-effect",
          label: "Record refund",
          description: "Record the refund effect tied to this resolution case.",
          icon: "₦",
          caseId,
        })}`
      : "",
  ]
    .filter(Boolean)
    .join("");
  const orderActionMenu = [
    workflowActions.length
      ? `
        <div class="order-detail-menu-section">
          <p class="order-detail-menu-label">Workflow actions</p>
          <div class="order-detail-menu-stack">
            ${workflowActions.join("")}
          </div>
        </div>
      `
      : "",
    secondaryActions
      ? `
        <div class="order-detail-menu-section">
          <p class="order-detail-menu-label">Cases and exceptions</p>
          <div class="order-detail-menu-stack">
            ${secondaryActions}
          </div>
        </div>
      `
      : "",
    can("print_batch.create") && printCount
      ? `
        <div class="order-detail-menu-section">
          <p class="order-detail-menu-label">Packing slip tools</p>
          <div class="order-detail-menu-stack">
            ${renderOrderMenuAction({
              action: "view-slip",
              label: "View slip",
              description: "Open the latest printed packing slip for this order.",
              icon: "▤",
            })}
          </div>
        </div>
      `
      : "",
    canFinanceLane()
      ? `
        <div class="order-detail-menu-section">
          <p class="order-detail-menu-label">Finance</p>
          <details class="order-detail-menu-disclosure" data-finance-note-panel>
            <summary class="order-detail-menu-item">
              <span class="order-detail-menu-icon">✎</span>
              <span class="order-detail-menu-text"><strong>Finance note</strong><span>Add or update a finance-only note.</span></span>
            </summary>
            <div class="order-detail-menu-disclosure-body">
              <form class="detail-note-form order-detail-note-form order-detail-menu-form" data-finance-note-form>
                <label>Finance note<textarea name="note" rows="4" maxlength="500" placeholder="Add a note explaining this finance step..." data-finance-note-input></textarea></label>
                <div class="detail-note-meta"><span class="detail-note-counter" data-finance-note-counter>0 / 500</span></div>
                <div class="detail-form-actions">
                  <button class="dub-button dub-button-outline" type="submit">Save finance note</button>
                </div>
              </form>
            </div>
          </details>
          ${
            showManualReview
              ? `
                <details class="order-detail-menu-disclosure" data-finance-tools>
                  <summary class="order-detail-menu-item">
                    <span class="order-detail-menu-icon">◎</span>
                    <span class="order-detail-menu-text"><strong>Manual payment review exception</strong><span>Only surfaced when the order is flagged for manual payment review.</span></span>
                  </summary>
                  <div class="order-detail-menu-disclosure-body">
                    <div class="order-detail-menu-copy">Use this only when Ymir or the payment relay has not yet populated the right payment or settlement truth.</div>
                    <form class="detail-form-grid order-detail-menu-form" data-finance-payment-form>
                      <div class="detail-system-copy detail-form-span">
                        <strong>Provider source</strong>
                        <span>Manual review is inferred by Cart Titan for this tool. Provider code is not operator-editable here.</span>
                      </div>
                      <label>Payment method
                        <select name="payment_method_code">
                          ${renderOptions(financePaymentMethodOptions, latestPayment?.payment_method_code || "card")}
                        </select>
                      </label>
                      <label>Provider reference<input name="provider_transaction_ref" value="${latestPayment?.provider_transaction_ref || ""}" /></label>
                      <label class="detail-form-span">Captured amount
                        <div class="money-input-row">
                          <select name="currency_code">
                            ${renderOptions(financeCurrencyOptions.map((value) => ({ value, label: value })), detail.currency_code || latestPayment?.currency_code || "NGN")}
                          </select>
                          <input name="amount_captured" type="number" inputmode="decimal" min="0" step="0.01" value="${latestPayment?.amount_captured || ""}" placeholder="0.00" />
                        </div>
                      </label>
                      <label>Verification
                        <select name="verification_status">
                          <option value="verified" ${selectedAttr(latestPayment?.verification_status || "verified", "verified")}>Verified</option>
                          <option value="mismatch" ${selectedAttr(latestPayment?.verification_status, "mismatch")}>Mismatch</option>
                          <option value="missing_reference" ${selectedAttr(latestPayment?.verification_status, "missing_reference")}>Missing reference</option>
                        </select>
                      </label>
                      <label>Payment state
                        <select name="payment_status">
                          ${renderOptions(financePaymentStatusOptions, latestPayment?.payment_status || "success")}
                        </select>
                      </label>
                      <label>Settlement state
                        <select name="settlement_status">
                          ${renderOptions(financeSettlementStatusOptions, latestPayment?.settlement_status || "")}
                        </select>
                      </label>
                      <div class="detail-form-actions">
                        <button class="dub-button dub-button-primary" type="submit">Record payment review</button>
                      </div>
                    </form>
                  </div>
                </details>
              `
              : ""
          }
        </div>
      `
      : "",
  ]
    .filter(Boolean)
    .join("");
  const createdAt = getOrderCreatedAt(detail, state.activeTimeline);
  const lineSubtotal = (detail.lines || []).reduce((sum, line) => sum + Number(line.line_total_amount || 0), 0);
  const fulfillmentGroup = fulfillmentMethodGroup(detail.fulfillment_method_code);
  const placedAt = detail.placed_at || createdAt;
  const destination = fulfillmentDestinationLabel(detail);

  return `
    <section class="ct-order-detail-page">
      <div class="ct-order-detail-topbar">
        <button class="ct-back-link" data-close-detail>
          <span aria-hidden="true">‹</span>
          Back to ${escapeHtml(activeOrderReturnLabel())}
        </button>
        <div class="ct-detail-crumb">Orders / <b>${escapeHtml(detail.external_order_ref)}</b></div>
      </div>
      <div class="ct-id-band">
        <div class="ct-id-top">
          <div class="ct-chip-strip">
            <span class="ct-chip ct-chip-muted">${detail.external_order_ref}</span>
            <span class="ct-chip ct-chip-status">${titleCase(detail.current_status)}</span>
            <span class="ct-chip ct-chip-${fulfillmentGroup}">${escapeHtml(fulfillmentLabel(detail))}</span>
          </div>
          <div class="ct-id-actions">
            ${
              can("print_batch.create")
                ? `<button class="dub-button dub-button-outline compact-btn ct-id-print-btn ${printDisabled ? "ct-id-print-btn-blocked" : ""}" data-action="print-one" ${printButtonAttrs}>${printDisabled ? "Printing blocked" : printCount ? "Reprint slip" : "Print slip"}</button>`
                : ""
            }
            ${
              orderActionMenu
                ? `
                  <details class="order-detail-menu" data-order-action-menu>
                    <summary class="icon-btn" aria-label="More actions">⋯</summary>
                    <div class="order-detail-menu-panel">
                      ${orderActionMenu}
                    </div>
                  </details>
                `
                : ""
            }
            <button class="icon-btn" data-close-detail>×</button>
          </div>
        </div>
        <div class="ct-id-customer">${escapeHtml(detail.customer_name_snapshot)}</div>
        <div class="ct-id-meta">
          <span><b>Total</b> ${money(detail.order_total_amount)}</span>
          <span><b>Placed</b> ${formatDateTime(placedAt)}</span>
          <span><b>Channel</b> ${escapeHtml(titleCase(detail.channel_code))}</span>
          ${
            destination
              ? `<span><b>${fulfillmentGroup === "delivery" ? "Destination" : "Pickup point"}</b> ${escapeHtml(destination)}</span>`
              : ""
          }
          ${
            detail.odoo_sale_order_ref
              ? `<span><b>Odoo sale</b> ${escapeHtml(detail.odoo_sale_order_ref)}</span>`
              : ""
          }
          <span><b>Cart Titan ID</b> <span class="ct-mono">${detail.id}</span></span>
          <button class="icon-btn order-detail-copy-btn" data-copy-order-id aria-label="Copy Cart Titan ID">⧉</button>
        </div>
      </div>
      <nav class="ct-order-detail-tabs" aria-label="Order detail sections">
        <a href="#sec-workflow">Workflow</a>
        <a href="#sec-items">Items</a>
        <a href="#sec-payment">Payment</a>
        <a href="#sec-comms">Customer comms</a>
        <a href="#sec-finance">Finance review</a>
        <a href="#sec-resolution">Resolution cases</a>
        <a href="#sec-feedback">Feedback</a>
        <a href="#sec-slip">Packing slip</a>
        <a href="#sec-audit">Audit history</a>
      </nav>
      <div class="ct-order-detail-page-body">
        <main class="ct-order-detail-main">
          <div id="sec-workflow">${renderWorkflowDrawerCard(detail)}</div>
          <div id="sec-items">${renderItemsDrawerCard(detail, lineSubtotal)}</div>
          <div id="sec-payment">${renderPaymentEvidenceCard(detail, latestPayment)}</div>
          ${renderDeliveryWorkspace(detail)}
          <div id="sec-comms">${renderCustomerCommsSection()}</div>
          <div id="sec-feedback">${renderOrderFeedbackSection(detail)}</div>
          <div id="sec-finance">${renderFinanceDrawerWorkspace(detail, caseId)}</div>
        </main>
        <aside class="ct-order-detail-side">
          <div id="sec-slip">${renderSlipWorkspace(detail)}</div>
          ${renderFulfillmentDrawerCard(detail)}
          <div id="sec-audit">
            <section class="order-detail-card">
              <div class="order-detail-card-head">
                <div class="order-detail-title-row">
                  <span class="order-detail-icon order-detail-icon-blue">◌</span>
                  <h3>Audit history</h3>
                </div>
              </div>
              ${renderAuditTimeline(state.activeTimeline)}
            </section>
          </div>
        </aside>
      </div>
    </section>
  `;
};

const renderDetailDrawer = () => {
  const detail = state.activeDetail;
  const caseId = detail.resolutions?.[0]?.id;
  const canFinance = can("payment_verification.review") || can("refund.approve");
  const latestPayment = detail.payment_snapshots?.[0] || null;
  const showManualReview = canFinanceLane() && needsManualFinancePaymentReview(detail);
  const printCount = detail.print_batch_ids?.length || 0;
  const printReadiness = getPrintReadiness(detail);
  const printDisabled = printReadiness.state === "blocked";
  const printButtonAttrs = printDisabled ? `disabled aria-disabled="true" title="${escapeHtml(printReadiness.reason)}"` : "";
  const workflowActions = [
    detail.current_status === "ready_to_pack" && can("order.pack.mark")
      ? renderOrderMenuAction({
          action: "mark-picked",
          label: "Mark picked",
          description: "Move this ready-to-pack order into the picked lane.",
          icon: "✓",
        })
      : "",
    detail.current_status === "picked" && can("qc.perform")
      ? renderOrderMenuAction({
          action: "mark-ready",
          label: "Mark ready",
          description: "Confirm QC passed and move the order to ready.",
          icon: "✓",
        })
      : "",
    detail.current_status === "picked" && can("qc.perform")
      ? renderOrderMenuAction({
          action: "rework",
          label: "Return for rework",
          description: "Send the order back when QC finds a packing issue.",
          icon: "↶",
        })
      : "",
  ].filter(Boolean);
  const secondaryActions = [
    can("resolution.case.create")
      ? renderOrderMenuAction({
          action: "cancel-case",
          label: "Open cancellation case",
          description: "Create a resolution case instead of directly cancelling the order.",
          icon: "!",
        })
      : "",
    canFinanceLane() && detail.current_status !== "finance_review"
      ? renderOrderMenuAction({
          action: "send-finance-review",
          label: "Send to finance review",
          description: "Move the order into the finance review lane.",
          icon: "₦",
        })
      : "",
    caseId && canFinance
      ? `${renderOrderMenuAction({
          action: "approve-case",
          label: "Approve case",
          description: "Approve the active resolution case for this order.",
          icon: "✓",
          caseId,
        })}${renderOrderMenuAction({
          action: "refund-effect",
          label: "Record refund",
          description: "Record the refund effect tied to this resolution case.",
          icon: "₦",
          caseId,
        })}`
      : "",
  ]
    .filter(Boolean)
    .join("");
  const createdAt = getOrderCreatedAt(detail, state.activeTimeline);
  const lineSubtotal = (detail.lines || []).reduce((sum, line) => sum + Number(line.line_total_amount || 0), 0);
  const fulfillmentGroup = fulfillmentMethodGroup(detail.fulfillment_method_code);
  const placedAt = detail.placed_at || createdAt;
  const destination = fulfillmentDestinationLabel(detail);
  const orderActionMenu = [
    workflowActions.length
      ? `
        <div class="order-detail-menu-section">
          <p class="order-detail-menu-label">Workflow actions</p>
          <div class="order-detail-menu-stack">
            ${workflowActions.join("")}
          </div>
        </div>
      `
      : "",
    secondaryActions
      ? `
        <div class="order-detail-menu-section">
          <p class="order-detail-menu-label">Cases and exceptions</p>
          <div class="order-detail-menu-stack">
            ${secondaryActions}
          </div>
        </div>
      `
      : "",
    can("print_batch.create") && printCount
      ? `
        <div class="order-detail-menu-section">
          <p class="order-detail-menu-label">Packing slip tools</p>
          <div class="order-detail-menu-stack">
            ${renderOrderMenuAction({
              action: "view-slip",
              label: "View slip",
              description: "Open the latest printed packing slip for this order.",
              icon: "▤",
            })}
          </div>
        </div>
      `
      : "",
    canFinanceLane()
      ? `
        <div class="order-detail-menu-section">
          <p class="order-detail-menu-label">Finance</p>
          <details class="order-detail-menu-disclosure" data-finance-note-panel>
            <summary class="order-detail-menu-item">
              <span class="order-detail-menu-icon">✎</span>
              <span class="order-detail-menu-text"><strong>Finance note</strong><span>Add or update a finance-only note.</span></span>
            </summary>
            <div class="order-detail-menu-disclosure-body">
              <form class="detail-note-form order-detail-note-form order-detail-menu-form" data-finance-note-form>
                <label>Finance note<textarea name="note" rows="4" maxlength="500" placeholder="Add a note explaining this finance step..." data-finance-note-input></textarea></label>
                <div class="detail-note-meta"><span class="detail-note-counter" data-finance-note-counter>0 / 500</span></div>
                <div class="detail-form-actions">
                  <button class="dub-button dub-button-outline" type="submit">Save finance note</button>
                </div>
              </form>
            </div>
          </details>
          ${
            showManualReview
              ? `
                <details class="order-detail-menu-disclosure" data-finance-tools>
                  <summary class="order-detail-menu-item">
                    <span class="order-detail-menu-icon">◎</span>
                    <span class="order-detail-menu-text"><strong>Manual payment review exception</strong><span>Only surfaced when the order is flagged for manual payment review.</span></span>
                  </summary>
                  <div class="order-detail-menu-disclosure-body">
                    <div class="order-detail-menu-copy">Use this only when Ymir or the payment relay has not yet populated the right payment or settlement truth.</div>
                    <form class="detail-form-grid order-detail-menu-form" data-finance-payment-form>
                      <div class="detail-system-copy detail-form-span">
                        <strong>Provider source</strong>
                        <span>Manual review is inferred by Cart Titan for this tool. Provider code is not operator-editable here.</span>
                      </div>
                      <label>Payment method
                        <select name="payment_method_code">
                          ${renderOptions(financePaymentMethodOptions, latestPayment?.payment_method_code || "card")}
                        </select>
                      </label>
                      <label>Provider reference<input name="provider_transaction_ref" value="${latestPayment?.provider_transaction_ref || ""}" /></label>
                      <label class="detail-form-span">Captured amount
                        <div class="money-input-row">
                          <select name="currency_code">
                            ${renderOptions(financeCurrencyOptions.map((value) => ({ value, label: value })), detail.currency_code || latestPayment?.currency_code || "NGN")}
                          </select>
                          <input name="amount_captured" type="number" inputmode="decimal" min="0" step="0.01" value="${latestPayment?.amount_captured || ""}" placeholder="0.00" />
                        </div>
                      </label>
                      <label>Verification
                        <select name="verification_status">
                          <option value="verified" ${selectedAttr(latestPayment?.verification_status || "verified", "verified")}>Verified</option>
                          <option value="mismatch" ${selectedAttr(latestPayment?.verification_status, "mismatch")}>Mismatch</option>
                          <option value="missing_reference" ${selectedAttr(latestPayment?.verification_status, "missing_reference")}>Missing reference</option>
                        </select>
                      </label>
                      <label>Payment state
                        <select name="payment_status">
                          ${renderOptions(financePaymentStatusOptions, latestPayment?.payment_status || "success")}
                        </select>
                      </label>
                      <label>Settlement state
                        <select name="settlement_status">
                          ${renderOptions(financeSettlementStatusOptions, latestPayment?.settlement_status || "")}
                        </select>
                      </label>
                      <div class="detail-form-actions">
                        <button class="dub-button dub-button-primary" type="submit">Record payment review</button>
                      </div>
                    </form>
                  </div>
                </details>
              `
              : ""
          }
        </div>
      `
      : "",
  ]
    .filter(Boolean)
    .join("");
  return `
    <aside class="drawer drawer-enter ct-order-drawer">
      <div class="ct-order-drawer-scroll">
      <div class="ct-id-band">
        <div class="ct-id-top">
          <div class="ct-chip-strip">
            <span class="ct-chip ct-chip-muted">${detail.external_order_ref}</span>
            <span class="ct-chip ct-chip-status">${titleCase(detail.current_status)}</span>
            <span class="ct-chip ct-chip-${fulfillmentGroup}">${escapeHtml(fulfillmentLabel(detail))}</span>
          </div>
          <div class="ct-id-actions">
          ${
            can("print_batch.create")
              ? `<button class="dub-button dub-button-outline compact-btn ct-id-print-btn ${printDisabled ? "ct-id-print-btn-blocked" : ""}" data-action="print-one" ${printButtonAttrs}>${printDisabled ? "Printing blocked" : printCount ? "Reprint slip" : "Print slip"}</button>`
              : ""
          }
          ${
            orderActionMenu
              ? `
                <details class="order-detail-menu" data-order-action-menu>
                  <summary class="icon-btn" aria-label="More actions">⋯</summary>
                  <div class="order-detail-menu-panel">
                    ${orderActionMenu}
                  </div>
                </details>
              `
              : ""
          }
          <button class="icon-btn" data-close-detail>×</button>
        </div>
        </div>
        <div class="ct-id-customer">${escapeHtml(detail.customer_name_snapshot)}</div>
        <div class="ct-id-meta">
          <span><b>Total</b> ${money(detail.order_total_amount)}</span>
          <span><b>Placed</b> ${formatDateTime(placedAt)}</span>
          <span><b>Channel</b> ${escapeHtml(titleCase(detail.channel_code))}</span>
          ${
            detail.customer_ref
              ? `<span><b>Customer ref</b> ${escapeHtml(detail.customer_ref)}</span>`
              : ""
          }
          ${
            destination
              ? `<span><b>${fulfillmentGroup === "delivery" ? "Destination" : "Pickup point"}</b> ${escapeHtml(destination)}</span>`
              : ""
          }
          ${
            detail.odoo_sale_order_ref
              ? `<span><b>Odoo sale</b> ${escapeHtml(detail.odoo_sale_order_ref)}</span>`
              : ""
          }
          <span><b>Cart Titan ID</b> <span class="ct-mono">${detail.id}</span></span>
          <button class="icon-btn order-detail-copy-btn" data-copy-order-id aria-label="Copy Cart Titan ID">⧉</button>
        </div>
      </div>
      <div class="ct-section-label">Workflow</div>
      ${renderWorkflowDrawerCard(detail)}
      <div class="ct-section-label">Fulfillment</div>
      ${renderFulfillmentDrawerCard(detail)}
      ${renderDeliveryWorkspace(detail)}
      ${renderSlipWorkspace(detail)}
      <div class="ct-section-label">Order contents</div>
      ${renderItemsDrawerCard(detail, lineSubtotal)}
      <div class="ct-section-label">Payment</div>
      ${renderPaymentEvidenceCard(detail, latestPayment)}
      ${renderCustomerCommsSection()}
      ${renderOrderFeedbackSection(detail)}
      ${renderFinanceDrawerWorkspace(detail, caseId)}
      <div class="ct-section-label">Audit</div>
      <section class="order-detail-card">
        <div class="order-detail-card-head">
          <div class="order-detail-title-row">
            <span class="order-detail-icon order-detail-icon-blue">◌</span>
            <h3>Audit history</h3>
          </div>
          ${
            state.activeTimeline?.length
              ? `<button class="dub-button dub-button-outline compact-btn" data-action="focus-history">View full history</button>`
              : ""
          }
        </div>
        ${renderAuditTimeline(state.activeTimeline)}
      </section>
      <div class="order-detail-footer ct-order-detail-footer">
        <span>Drawer ID: ${detail.external_order_ref}</span>
        <span>Created: ${formatDateTime(createdAt)}</span>
      </div>
      </div>
    </aside>
  `;
};

const renderPage = () => {
  if (!canAccessPage(state.page)) {
    return renderStaticPage("Restricted workspace", "This workspace is not available for your current role and permissions.", { restricted: true });
  }
  if (state.activeDetail) return renderOrderDetailPage();
  if (state.page === "overview") return renderOverview();
  if (state.page === "orders") return renderOrders();
  if (state.page === "deliveries") return renderDeliveries();
  if (state.page === "productivity") return renderProductivityPage();
  if (state.page === "messages") return renderCustomerCommsPage();
  if (state.page === "reports") {
    return renderFinanceReview();
  }
  if (state.page === "exports") {
    return renderStaticPage(
      "Exports",
      state.exportManifest?.message || "Snapshots, operational exports, and downstream packet outputs will live here.",
    );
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

    const settingsUserForm = event.target instanceof HTMLFormElement ? event.target.closest("[data-settings-user-form]") : null;
    if (settingsUserForm instanceof HTMLFormElement) {
      event.preventDefault();
      await saveSettingsUser();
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

    const productivityKpiForm = event.target instanceof HTMLFormElement ? event.target.closest("[data-productivity-kpi-form]") : null;
    if (productivityKpiForm instanceof HTMLFormElement) {
      event.preventDefault();
      await saveProductivityKpi(productivityKpiForm);
      return;
    }

    const deliveryAssignmentForm = event.target instanceof HTMLFormElement ? event.target.closest("[data-delivery-assignment-form]") : null;
    if (deliveryAssignmentForm instanceof HTMLFormElement) {
      event.preventDefault();
      await saveDeliveryAssignment(deliveryAssignmentForm);
      return;
    }

    const deliveryMappingForm = event.target instanceof HTMLFormElement ? event.target.closest("[data-delivery-mapping-form]") : null;
    if (deliveryMappingForm instanceof HTMLFormElement) {
      event.preventDefault();
      await saveDeliveryMapping(deliveryMappingForm);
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

    const pickupNotificationForm = event.target instanceof HTMLFormElement ? event.target.closest("[data-pickup-notification-form]") : null;
    if (pickupNotificationForm instanceof HTMLFormElement) {
      event.preventDefault();
      await savePickupNotification(pickupNotificationForm);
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

  app.addEventListener("input", (event) => {
    const target = event.target;
    if (!(target instanceof HTMLInputElement)) return;
    if (!target.closest("[data-settings-user-form]")) return;

    if (target.name === "first_name" || target.name === "last_name" || target.name === "email") {
      state.settingsUserForm = {
        ...state.settingsUserForm,
        [target.name]: target.value,
      };
      invalidateUserPasswordDraft();
      return;
    }
  });

  app.addEventListener("change", async (event) => {
    const target = event.target;
    if (!(target instanceof HTMLInputElement)) return;
    if (!target.matches("[data-date-from], [data-date-to]")) return;
    state.dateFrom = app.querySelector("[data-date-from]")?.value || "";
    state.dateTo = app.querySelector("[data-date-to]")?.value || "";
    resetOrderPager();
    resetDeliveryPager();
    state.selectedOrderIds.clear();
    resetFinanceSelection();
    resetFinancePager();
    await loadQueue();
  });

  app.addEventListener("change", (event) => {
    const target = event.target;
    if (!(target instanceof HTMLInputElement)) return;
    if (!target.closest("[data-settings-user-form]")) return;

    if (target.name === "role_codes") {
      const next = new Set(state.settingsUserForm.role_codes || []);
      if (target.checked) next.add(target.value);
      else next.delete(target.value);
      state.settingsUserForm = {
        ...state.settingsUserForm,
        role_codes: [...next],
      };
      invalidateUserPasswordDraft();
      render();
      return;
    }

    if (target.name === "send_welcome_email" || target.name === "is_active") {
      state.settingsUserForm = {
        ...state.settingsUserForm,
        [target.name]: target.checked,
      };
      render();
    }
  });

  app.addEventListener("click", async (event) => {
    const detailTab = event.target.closest(".ct-order-detail-tabs a");
    if (detailTab && state.activeDetail) {
      event.preventDefault();
      const section = app.querySelector(detailTab.getAttribute("href"));
      if (section) section.scrollIntoView({ block: "start", behavior: "smooth" });
      return;
    }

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

    if (target.matches("[data-open-customer-comms-page]")) {
      await openCustomerCommsPage(target.dataset.openCustomerCommsPage);
      return;
    }

    if (target.matches("[data-copy-feedback-link]")) {
      const link = target.dataset.copyFeedbackLink;
      if (navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(link);
        showToast("Feedback link copied.", "success");
      } else {
        window.prompt("Copy order feedback link", link);
      }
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

    if (target.matches("[data-users-open-modal]")) {
      state.settingsUserModalOpen = true;
      resetSettingsUserForm();
      render();
      return;
    }

    if (target.matches("[data-users-close-modal]")) {
      state.settingsUserModalOpen = false;
      resetSettingsUserForm();
      render();
      return;
    }

    if (target.matches("[data-users-generate-password]")) {
      await generateSettingsUserPassword();
      return;
    }

    if (target.matches("[data-coverage-toggle]")) {
      await safeRun(async () => {
        await api("/settings/coverage", {
          method: "PATCH",
          body: JSON.stringify({
            store_code: target.dataset.coverageStore,
            delivery_area_code: target.dataset.coverageArea,
            reference_lga_code: target.dataset.coverageLga || null,
            [target.dataset.coverageToggle]: target.dataset.coverageNext === "true",
          }),
        });
        state.settingsCoverage = await api("/settings/coverage");
      });
      return;
    }

    if (target.matches("[data-coverage-bootstrap-states]")) {
      await safeRun(async () => {
        await api("/settings/coverage/reference-states/bootstrap", { method: "POST" });
        state.settingsCoverage = await api("/settings/coverage");
        state.settingsCoverageMeta = await api("/settings/coverage/meta");
      });
      return;
    }

    if (target.matches("[data-coverage-import-reference]")) {
      const payloadField = app.querySelector("[data-coverage-import-payload]");
      await safeRun(async () => {
        const parsed = JSON.parse(payloadField?.value || "{}");
        await api("/settings/coverage/reference-geography/import", {
          method: "POST",
          body: JSON.stringify(parsed),
        });
        state.settingsCoverage = await api("/settings/coverage");
        state.settingsCoverageMeta = await api("/settings/coverage/meta");
      });
      return;
    }

    if (target.matches("[data-coverage-map-save]")) {
      const select = app.querySelector(
        `[data-coverage-area-select][data-coverage-store="${target.dataset.coverageStore}"][data-coverage-lga="${target.dataset.coverageLga}"]`,
      );
      await safeRun(async () => {
        await api("/settings/coverage", {
          method: "PATCH",
          body: JSON.stringify({
            store_code: target.dataset.coverageStore,
            reference_lga_code: target.dataset.coverageLga,
            delivery_area_code: select?.value || "",
            visible: true,
            serviceable: true,
          }),
        });
        state.settingsCoverage = await api("/settings/coverage");
      });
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

    if (target.matches("[data-order-fulfillment]")) {
      state.orderFulfillmentFilter = target.dataset.orderFulfillment;
      state.selectedOrderIds.clear();
      resetOrderPager();
      await loadQueue();
      return;
    }

    if (target.matches("[data-order-service-level]")) {
      state.orderServiceLevelFilter = target.dataset.orderServiceLevel;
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

    if (target.matches("[data-delivery-fulfillment]")) {
      state.deliveryFulfillmentFilter = target.dataset.deliveryFulfillment;
      resetDeliveryPager();
      await loadQueue();
      return;
    }

    if (target.matches("[data-delivery-service-level]")) {
      state.deliveryServiceLevelFilter = target.dataset.deliveryServiceLevel;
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

    if (target.matches("[data-productivity-filter-apply]")) {
      state.productivityStartDate = app.querySelector("[data-productivity-start]")?.value || state.productivityStartDate;
      state.productivityEndDate = app.querySelector("[data-productivity-end]")?.value || state.productivityEndDate;
      await loadQueue();
      return;
    }

    if (target.matches("[data-search-submit]")) {
      state.search = app.querySelector("[data-search-input]")?.value || "";
      resetOrderPager();
      resetDeliveryPager();
      state.selectedOrderIds.clear();
      resetFinanceSelection();
      resetFinancePager();
      await loadQueue();
      return;
    }

    if (target.matches("[data-date-filter-apply]")) {
      state.dateFrom = app.querySelector("[data-date-from]")?.value || "";
      state.dateTo = app.querySelector("[data-date-to]")?.value || "";
      resetOrderPager();
      resetDeliveryPager();
      state.selectedOrderIds.clear();
      resetFinanceSelection();
      resetFinancePager();
      await loadQueue();
      return;
    }

    if (target.matches("[data-date-filter-clear]")) {
      state.dateFrom = "";
      state.dateTo = "";
      resetOrderPager();
      resetDeliveryPager();
      state.selectedOrderIds.clear();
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

    if (target.matches("[data-export-selected-orders]")) {
      exportSelectedOrderRows();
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
      state.activeCustomerComms = null;
      state.deliveryAssignmentOptions = null;
      state.deliveryMappingOptions = null;
      render();
      return;
    }

    if (target.matches("[data-close-overlay]")) {
      state.activeOrderId = null;
      state.activeDetail = null;
      state.activeTimeline = [];
      state.activeCustomerComms = null;
      state.deliveryAssignmentOptions = null;
      state.deliveryMappingOptions = null;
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
      clearToast({ renderNow: true });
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

    const actionTarget = target.closest("[data-action]");
    if (actionTarget) {
      await handleAction(actionTarget.dataset.action, actionTarget.dataset.caseId);
      return;
    }

    if (target.matches("[data-retry-customer-comm]")) {
      await retryCustomerComm(target.dataset.retryCustomerComm);
      return;
    }

    if (target.matches("[data-replay-customer-comms]")) {
      await replayCustomerComms();
      return;
    }

    if (state.accountMenuOpen) {
      state.accountMenuOpen = false;
      render();
    }
  });

  app.addEventListener("change", (event) => {
    const target = event.target;
    if (!(target instanceof HTMLInputElement)) return;
    if (target.matches("[data-select-all-orders]")) {
      const rows = orderVisibleRows();
      if (target.checked) rows.forEach((row) => state.selectedOrderIds.add(row.id));
      else rows.forEach((row) => state.selectedOrderIds.delete(row.id));
      render();
      return;
    }
    const input = target.closest("[data-select-order]");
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
    if (!target.matches("[data-delivery-area-select]")) return;
    const coverageField = target.closest("form")?.querySelector('[name="coverage_code"]');
    if (coverageField instanceof HTMLSelectElement) {
      coverageField.value = target.selectedOptions?.[0]?.dataset.coverageCode || "";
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
    showToast("You do not have access to that workspace.", "warning");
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
  state.activeCustomerComms = null;
  state.customerCommsPageOrderId = nextPage === "messages" ? new URL(window.location.href).searchParams.get("order") || null : null;
  state.customerCommsPageDetail = null;
  state.customerCommsPageData = null;
  state.deliveryAssignmentOptions = null;
  state.deliveryMappingOptions = null;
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
    showToast("Scan or enter a Cart Titan order operation ID first.", "warning");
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
    note: note || "Backward override applied from order detail page",
  });
};

const handleAction = async (action, caseId) => {
  const id = state.activeDetail.id;
  const latestAssignment = state.activeDetail.assignments?.[0];
  if (action === "print-one") {
    const blockedReason = getPrintBlockReason(state.activeDetail);
    if (blockedReason) {
      showToast(printBlockedMessage({ order: state.activeDetail, reason: blockedReason }), "warning");
      return;
    }
    return handlePrintOrderIds([id], "Single slip printed");
  }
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
  if (action === "create-feedback-link") {
    return safeRun(async () => {
      const response = await api(`/orders/${id}/feedback-requests`, {
        method: "POST",
        body: JSON.stringify({ trigger_event_type: state.activeDetail.current_status || "manual" }),
      });
      await refresh();
      if (navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(response.public_url);
        showToast("Feedback link created and copied.", "success");
      } else {
        window.prompt("Copy order feedback link", response.public_url);
      }
    });
  }
  if (action === "mark-collected") return postAction(`/deliveries/${id}/pickup-complete`, { note: "Pickup completed by operator." });
  if (action === "pickup-complete") return postAction(`/deliveries/${id}/pickup-complete`, { note: "Pickup completed by operator." });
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
  drawerSlot.innerHTML = !state.activeDetail && state.page === "settings" && state.activeProviderCode ? renderProviderDetail() : "";
  if (!state.activeDetail && state.page === "orders" && state.quickPickOpen && can("order.pack.mark")) {
    drawerSlot.innerHTML = renderQuickPickDrawer();
  }
  if (!state.activeDetail && state.page === "settings" && state.activeSettingsRecordId) {
    drawerSlot.innerHTML =
      state.settingsSection === "coverage"
        ? ""
        : state.settingsSection === "deliveryRules"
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

if (workspaceSurface) {
  mountSpecialSurface({ app, surface: workspaceSurface });
} else {
  bindEvents();
  syncPageFromLocation();
  refresh();
}
