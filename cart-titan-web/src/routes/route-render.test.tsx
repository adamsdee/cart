import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AppShell } from "../app/AppShell";
import { AuthProvider } from "../shared/auth/AuthContext";
import { CustomerCommsPage } from "./customer-comms/CustomerCommsPage";
import { DiagnosticsPage } from "./diagnostics/DiagnosticsPage";
import { ExportsPage } from "./exports/ExportsPage";
import { FinanceReviewPage } from "./finance-review/FinanceReviewPage";
import { LogisticsPage } from "./logistics/LogisticsPage";
import { OrderDetailPage } from "./orders/OrderDetailPage";
import { OrdersPage } from "./orders/OrdersPage";
import { OverviewPage } from "./overview/OverviewPage";
import { ProductivityPage } from "./productivity/ProductivityPage";
import { SettlementReviewPage } from "./settlement-review/SettlementReviewPage";
import { SettingsPage } from "./settings/SettingsPage";
import type { AuthUser, OrderDetail, QueueResponse, TimelineEntry } from "../shared/api/types";
import { getPrintBlockReason } from "../shared/orders/packingSlips";

const fullAccessUser: AuthUser = {
  id: "user-1",
  email: "ops@example.com",
  name: "Ops User",
  role_codes: ["head_ops"],
  permissions: [
    "queue.read",
    "order.read",
    "print_batch.create",
    "order.pack.mark",
    "qc.perform",
    "provider.assign",
    "provider_status.update",
    "handover.record",
    "proof.capture",
    "delivery_cost.record",
    "pickup.notification.send",
    "pickup.collection.record",
    "payment_verification.review",
    "settlement_status.read",
    "refund.initiate",
    "refund.approve",
    "order.reconciliation.retry",
    "admin.settings",
    "view_cart_titan_diagnostics",
    "productivity.read",
    "productivity.manage",
  ],
};

const orderId = "11111111-1111-1111-1111-111111111111";

const queueItem = {
  id: orderId,
  external_order_ref: "BB-100",
  customer_name: "Ada Buyer",
  channel_code: "woo",
  route_code: "lagos",
  fulfillment_method_code: "delivery",
  service_level_code: "same_day",
  coverage_code: "lagos_mainland",
  delivery_area_code: "ikeja",
  state_code: "LA",
  fulfillment_label: "Delivery",
  current_status: "needs_printing",
  payment_state: "cleared",
  verification_status: "verified",
  item_count: 1,
  order_total_amount: "12000",
  checkout_delivery_charge_amount: "3000",
  latest_operational_event_at: "2026-08-26T12:00:00Z",
  latest_provider_code: "fez",
  latest_provider_reference: null,
  proof_status: "pending",
  is_actionable: true,
  bucket: "needs_printing",
};

const emptyQueue: QueueResponse = {
  buckets: [{ key: "needs_printing", label: "Needs printing", count: 0, is_visible: true }],
  active_bucket: "needs_printing",
  fulfillment_filters: [],
  service_level_filters: [],
  items: [],
  total: 0,
  limit: 25,
  offset: 0,
};

const queueWithItem: QueueResponse = {
  ...emptyQueue,
  buckets: [
    { key: "needs_printing", label: "Needs printing", count: 1, is_visible: true },
    { key: "ready_to_pack", label: "Ready to Pack", count: 0, is_visible: true },
  ],
  fulfillment_filters: [{ key: "delivery", label: "Delivery", count: 1 }],
  service_level_filters: [{ key: "same_day", label: "Same day", count: 1 }],
  items: [queueItem],
  total: 1,
};

const orderDetail: OrderDetail = {
  ...queueItem,
  storefront_code: "buybetter",
  route_name: "Lagos",
  customer_name_snapshot: "Ada Buyer",
  currency_code: "NGN",
  reconciliation_block_reasons: [],
  approved_zero_value_exception: false,
  odoo_sale_order_ref: "SO001",
  odoo_delivery_ref: null,
  placed_at: "2026-08-26T11:00:00Z",
  created_at: "2026-08-26T11:00:00Z",
  lines: [{ id: "line-1", sku: "SKU-1", product_name_snapshot: "Serum", quantity_ordered: 1, line_total_amount: "9000" }],
  assignments: [{ id: "assignment-1", provider_code: "fez", provider_name: "FEZ", provider_mode: "sheet_update", assignment_status: "assigned", provider_reference: null, estimated_delivery_cost_amount: null, actual_delivery_cost_amount: null, assigned_at: "2026-08-26T12:00:00Z", note: null }],
  resolutions: [],
  payment_snapshots: [],
  print_batch_ids: [] as string[],
};

// Native <dialog> focus behaviour is covered separately in Chromium.
Object.defineProperty(HTMLDialogElement.prototype, "showModal", { configurable: true, value() { this.setAttribute("open", ""); } });
Object.defineProperty(HTMLDialogElement.prototype, "close", { configurable: true, value() { this.removeAttribute("open"); } });

const settlementList = {
  items: [
    {
      id: "batch-paystack-1",
      merchant_account_id: "105808", account_label: "Website", bank_label: "Stanbic", bank_last4: "6043", currency: "NGN",
      review_token: "current-review", membership_complete: true, posting_state: "unposted", provider_status: "success",
      blocking_reasons: ["settlement_exception_open"],
      provider_code: "paystack",
      settlement_reference: "11700253",
      settlement_date: "2026-09-11",
      gross_amount: "6532453.83",
      fee_amount: "80669.81",
      net_amount: "6451784.02",
      transaction_count: 93,
      matched_count: 88,
      open_exception_count: 5,
      status: "action_needed",
    },
    {
      id: "batch-opay-1",
      merchant_account_id: "1798421", account_label: "POS", bank_label: "Moniepoint", bank_last4: "1562", currency: "NGN",
      review_token: "current-review-clean", membership_complete: true, posting_state: "unposted", provider_status: "success",
      bank_evidence: { eligible: true, reference: "BANK/TEST/1", date: "2026-11-08", amount: "4158693.60", verified_by: "finance@test.invalid", verified_at: "2026-11-08T12:00:00Z" },
      blocking_reasons: [],
      provider_code: "paystack",
      settlement_reference: "11699871",
      settlement_date: "2026-09-12",
      gross_amount: "4221009.00",
      fee_amount: "62315.40",
      net_amount: "4158693.60",
      transaction_count: 72,
      matched_count: 72,
      open_exception_count: 0,
      status: "ready_to_post",
    },
  ],
  summary: { action_needed: 1, ready_to_post: 1 },
  reports: [{ status: "ready_to_post", currency: "NGN", payout_count: 1, net_amount: "4158693.60" }],
  total: 2,
  limit: 50,
  offset: 0,
};

const settlementDetail = {
  ...settlementList.items[0],
  first_issue: undefined as unknown,
  transactions: [
    {
      id: "transaction-1",
      provider_code: "paystack",
      settlement_reference: "11700253",
      transaction_reference: "504750_1786096804",
      alternate_references: ["504750"],
      settlement_status: "settled",
      status: "exception",
      currency: "NGN",
      gross_amount: "29332.00",
      fee_amount: "539.98",
      net_amount: "28792.02",
      settled_at: "2026-08-07T10:04:00Z",
      match: { match_status: "unmatched", match_reason: "No matching Woo payment verification record." },
      exceptions: [
        {
          id: "exception-1",
          exception_code: "missing_payment_verification",
          severity: "warning",
          status: "open",
          summary: "No matching Woo order payment found.",
          required_action: "Review Paystack evidence before closing.",
          raw_context: { commerce_context: { woo_order_id: "504750", woo_status: "cancelled" } },
          created_at: "2026-09-13T12:00:00Z",
        },
      ],
    },
  ],
};

settlementDetail.first_issue = settlementDetail.transactions[0];

const cleanSettlementDetail = {
  ...settlementList.items[1],
  transactions: [
    {
      id: "transaction-2",
      provider_code: "opay",
      settlement_reference: "11699871",
      transaction_reference: "OPAY-REF-1",
      alternate_references: ["504900"],
      settlement_status: "settled",
      status: "matched",
      currency: "NGN",
      gross_amount: "12000.00",
      fee_amount: "180.00",
      net_amount: "11820.00",
      settled_at: "2026-09-12T10:00:00Z",
      match: { match_status: "matched", match_reason: "Exact provider reference match." },
      exceptions: [],
    },
  ],
};

const response = (payload: unknown, status = 200) =>
  new Response(JSON.stringify(payload), {
    status,
    headers: { "Content-Type": "application/json" },
  });

const deferred = <T,>() => {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((done) => {
    resolve = done;
  });
  return { promise, resolve };
};

const installFetchMock = (user: AuthUser | null = fullAccessUser, queue: QueueResponse = emptyQueue, detail: typeof orderDetail = orderDetail, timeline: TimelineEntry[] = []) => {
  let detailRead = false;
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = new URL(String(input), "http://127.0.0.1:8000");
      const path = url.pathname.startsWith("/api/") ? url.pathname.slice(4) : url.pathname;
      if (path === "/workflow/eligibility") return response({ items: (detailRead ? [detail] : queue.items).map(row => ({
        id: row.id, external_order_ref: row.external_order_ref, version: "latest_operational_event_at" in row ? row.latest_operational_event_at : "2026-10-12T00:00:00Z",
        actions: { picked: row.current_status === "ready_to_pack" ? null : "Requires ready to pack", ready: row.current_status === "picked" ? null : "Requires picked", rework: row.current_status === "picked" ? null : "Requires picked" }, providers: [], assignment_id: null, provider_code: null,
      })) });
      if (path === "/auth/me") return user ? response(user) : response({ detail: "unauthorized" }, 401);
      if (path === "/overview") return response({ ready_to_pack: 0, picked: 0, ready: 0, in_progress: 0, needs_attention: 0, overdue_summary: { total: 0, items: [] } });
      if (path === "/finance/settlements") return response(settlementList);
      if (path === "/finance/settlements/paystack/11700253") return response(settlementDetail);
      if (path === "/finance/settlements/paystack/11699871") return response(cleanSettlementDetail);
      if (path === "/finance/settlement-transactions/transaction-1/candidates") return response({ items: [{ id: "payment-1", model: "payment_verification", reference: "504750", amount: "29332.00", currency: "NGN", merchant_account_id: "105808" }] });
      if (path === "/finance/settlement-exceptions/exception-1/resolve" && init?.method === "POST") return response({ status: "resolved" });
      if (path === "/finance/settlements/paystack/11699871/post-to-odoo" && init?.method === "POST") return response({ status: "posted", odoo_move_name: "MISC/2026/0001" });
      if (path === "/settlements") return response(settlementList);
      if (path === "/settlements/paystack/11700253") return response(settlementDetail);
      if (path === "/settlements/opay/11699871") return response(cleanSettlementDetail);
      if (path === "/settlements/exceptions/exception-1/resolve" && init?.method === "POST") return response({ status: "resolved", exception_id: "exception-1", resolution_action: "mark_external" });
      if (path === "/settlements/opay/11699871/post-to-odoo" && init?.method === "POST") return response({ status: "posted", odoo_move_name: "MISC/2026/0001" });
      if (path === "/orders" || path === "/deliveries") return response(queue);
      if (path === `/orders/${orderId}`) { detailRead = true; return response(detail); }
      if (path === `/orders/${orderId}/timeline`) return response(timeline);
      if (path === `/orders/${orderId}/source-truth`) return response({
        status: "available",
        source_ref: "woo_order:BB-100",
        source_status: "processing",
        source_total_amount: "12000",
        source_delivery_charge_amount: "3000",
        cart_total_amount: "12000",
        cart_line_count: 1,
        source_line_count: 1,
        mismatch_reasons: [],
        lines: [{ sku: "SKU-1", name: "Serum", quantity: 1, line_total_amount: "9000" }],
        notes: [],
      });
      if (path === `/orders/${orderId}/customer-comms`) return response({ status: "ok", summary: { total_notifications: 0, sent: 0, pending: 0, processing: 0, failed: 0, suppressed: 0, retryable: 0 }, items: [] });
      if (path === `/orders/${orderId}/delivery-mapping-options`) return response({ items: [{ delivery_area_code: "ikeja", delivery_area_label: "Ikeja", coverage_code: "lagos_mainland", coverage_label: "Lagos Mainland", state_code: "LA" }] });
      if (path === "/orders/packing-slips/pdf" && (init?.method === "POST" || (input && typeof input !== "string"))) return new Response("pdf", { status: 200, headers: { "Content-Type": "application/pdf" } });
      if (path.endsWith("/mark-ready") || path.endsWith("/handover") || path.endsWith("/mark-picked")) return response({ status: "ok", order_operation_id: orderId });
      if (path.endsWith("/assign-provider") || path.endsWith("/status-updates") || path.endsWith("/pickup-notification") || path.endsWith("/pickup-complete")) return response({ status: "ok", order_operation_id: orderId });
      if (path.endsWith("/customer-comms/replay")) return response({ status: "replay_requested" });
      if (path.endsWith("/feedback-requests")) return response({ public_url: "https://feedback.example/orders/BB-100" });
      if (path === "/exports/manifest") return response({ workspace: "exports", access_rule: "queue.read", items: [], message: "No exports yet." });
      if (path === "/finance/settlements") return response({ items: [], total: 0, limit: 100, offset: 0 });
      if (path === "/productivity/kpis") return response({
        metrics: [],
        kpis: [
          {
            team_code: "order_processing",
            team_label: "Order Processing",
            metric_code: "order_accuracy",
            metric_label: "Order Accuracy",
            calculation: "Error-free orders ÷ orders processed × 100",
            target_label: "At least 99%",
            weight_percent: "25",
            measurement_mode: "manual",
            target_value: "99.00",
            period_code: "daily",
            is_active: true,
          },
          {
            team_code: "logistics",
            team_label: "Logistics",
            metric_code: "delivery_success_rate",
            metric_label: "Delivery Success Rate",
            calculation: "Successfully delivered orders ÷ dispatched orders × 100",
            target_label: "At least 95%",
            weight_percent: "25",
            measurement_mode: "manual",
            target_value: "95.00",
            period_code: "daily",
            is_active: true,
          },
        ],
      });
      if (path === "/productivity/summary") return response({
        start_date: "2026-08-26",
        end_date: "2026-08-26",
        day_count: 1,
        teams: [
          {
            team_code: "order_processing",
            team_label: "Order Processing",
            total_actions: 7,
            metrics: [],
            actors: [
              {
                actor_ref: "amaka@buybetter.ng",
                total_actions: 7,
                metrics: [
                  { metric_code: "slips_printed", metric_label: "Slips printed", actual_value: 3 },
                  { metric_code: "orders_picked", metric_label: "Orders picked", actual_value: 2 },
                  { metric_code: "qc_passed", metric_label: "QC passed", actual_value: 2 },
                ],
              },
            ],
          },
        ],
      });
      if (path === "/settings/free-delivery-policy/meta") return response({
        store_options: [{ value: "trr", label: "TRR" }],
        channel_options: [{ value: "woocommerce", label: "WooCommerce" }],
        currency_options: [{ value: "NGN", label: "NGN" }],
      });
      if (path === "/settings/free-delivery-policy") {
        if (init?.method === "PATCH") return response({ id: "policy-1", is_enabled: false, threshold_amount: "120000.00" });
        return response({ items: [], defaults: { is_enabled: false, threshold_amount: "120000.00", currency_code: "NGN" } });
      }
      if (path === "/settings/pricing-rules") return response({ items: [{ id: "apo-price", area_label: "AP Filling Station, Apo", store_code: "uby", customer_charge_amount: "3500.00", fulfillment_method_code: "locker_pickup", is_active: true, approval_status: "approved" }] });
      if (path === "/settings/pricing-rules/apo-price") return response({ id: "apo-price", area_label: "AP Filling Station, Apo", store_code: "uby", customer_charge_amount: "3500.00", currency_code: "NGN" });
      if (path.startsWith("/settings/")) return response({ items: [] });
      if (path === "/diagnostics/quote-audits") return response({ items: [], total: 0 });
      return response({});
    }),
  );
};

const renderRoute = (path: string) => {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const router = createMemoryRouter(
    [
      {
        path: "/",
        element: <AppShell />,
        children: [
          { index: true, element: <OverviewPage /> },
          { path: "orders", element: <OrdersPage /> },
          { path: "orders/:orderId", element: <OrderDetailPage routeKind="orders" /> },
          { path: "logistics", element: <LogisticsPage /> },
          { path: "logistics/:orderId", element: <OrderDetailPage routeKind="logistics" /> },
          { path: "productivity", element: <ProductivityPage /> },
          { path: "finance-review", element: <FinanceReviewPage /> },
          { path: "finance-review/:orderId", element: <OrderDetailPage routeKind="finance" /> },
          { path: "settlement-review", element: <SettlementReviewPage /> },
          { path: "exports", element: <ExportsPage /> },
          { path: "customer-comms", element: <CustomerCommsPage /> },
          { path: "settings", element: <SettingsPage /> },
          { path: "diagnostics", element: <DiagnosticsPage /> },
        ],
      },
    ],
    { initialEntries: [path] },
  );

  const result = render(
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <RouterProvider router={router} />
      </AuthProvider>
    </QueryClientProvider>,
  );

  return { ...result, router };
};

describe("route-owned Cart Titan frontend", () => {
  beforeEach(() => {
    installFetchMock();
    vi.stubGlobal("open", vi.fn());
    URL.createObjectURL = vi.fn(() => "blob:cart-titan-slip");
    URL.revokeObjectURL = vi.fn();
  });

  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
  });

  it.each([
    ["/", "Operations overview"],
    ["/orders", "Orders"],
    ["/logistics", "Logistics"],
    ["/productivity", "Productivity"],
    ["/finance-review", "Finance review"],
    ["/settlement-review", "Settlements"],
    ["/exports", "Operational packets"],
    ["/customer-comms", "Notification trace"],
    ["/settings", "Operational settings and routing control."],
    ["/diagnostics", "Quote and integration audits"],
  ])("renders %s through the React shell", async (path, title) => {
    renderRoute(path);

    expect(await screen.findByRole("heading", { name: title, level: 1 })).toBeInTheDocument();
  });

  it("renders the redesigned overview from existing Cart Titan endpoints", async () => {
    const paginatedPreview = {
      ...queueWithItem,
      items: Array.from({ length: 5 }, (_, index) => ({
        ...queueItem,
        id: `11111111-1111-1111-1111-11111111110${index}`,
        external_order_ref: `BB-10${index}`,
        latest_operational_event_at: `2026-08-26T12:0${index}:00Z`,
      })),
      total: 5,
    };
    installFetchMock(fullAccessUser, paginatedPreview);
    renderRoute("/");

    expect(await screen.findByRole("heading", { name: "Operations overview", level: 1 })).toBeInTheDocument();
    expect(await screen.findByText("Operational scorecard")).toBeInTheDocument();
    expect(await screen.findByText("Live activity")).toBeInTheDocument();
    expect(await screen.findByText("Order processing")).toBeInTheDocument();
    expect(await screen.findByText("amaka@buybetter.ng")).toBeInTheDocument();
    expect(await screen.findByRole("link", { name: "Full scorecard" })).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: "Next activity page" })).toBeEnabled();

    await waitFor(() => {
      const calls = (fetch as unknown as ReturnType<typeof vi.fn>).mock.calls.map(([input]) => String(input));
      expect(calls.some((url) => url.includes("/overview"))).toBe(true);
      expect(calls.some((url) => url.includes("/orders?bucket=needs_printing"))).toBe(true);
      expect(calls.some((url) => url.includes("/deliveries?bucket=ready"))).toBe(true);
      expect(calls.some((url) => url.includes("/productivity/summary"))).toBe(true);
    });
  });

  it("shows a blocked state when a user reaches a restricted route", async () => {
    installFetchMock({ ...fullAccessUser, permissions: ["queue.read"], role_codes: [] });

    renderRoute("/diagnostics");

    expect(await screen.findByText("Restricted workspace")).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByText("Quote and integration audits")).not.toBeInTheDocument());
  });

  it("links an actual verified payment while retaining the payout context", async () => {
    const { container } = renderRoute("/settlement-review");
    expect(await screen.findByRole("heading", { name: "Settlements", level: 1 })).toBeInTheDocument();
    await waitFor(() => expect(container.querySelector(".settlements-workspace .s-table")).toBeInTheDocument());
    fireEvent.click(await screen.findByRole("button", { name: "Review payout 11700253" }));
    expect(await screen.findByRole("heading", { name: "Review payout", level: 1 })).toBeInTheDocument();
    expect(screen.getByText("504750_1786096804")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Post to Odoo" })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Find matching payment/ }));
    const dialog = await screen.findByRole("dialog", { name: "Link a verified payment" });
    expect(within(dialog).getByText("Results stay within this merchant account.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Link payment" })).toBeDisabled();
    fireEvent.click(await screen.findByRole("radio"));
    fireEvent.click(screen.getByRole("button", { name: "Link payment" }));
    await waitFor(() => {
      const calls = (fetch as unknown as ReturnType<typeof vi.fn>).mock.calls;
      const call = calls.find(([input, init]) => String(input).includes("/finance/settlement-exceptions/exception-1/resolve") && init?.method === "POST");
      expect(call).toBeTruthy();
      expect(JSON.parse(String(call?.[1]?.body))).toEqual({ action: "attach_missing_payment", payment_verification_id: "payment-1" });
    });
  });

  it("explains the bank import handoff and keeps an empty receipt check unverified", async () => {
    const originalFetch = globalThis.fetch;
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      if (String(input).includes("/bank-candidates")) return response({ items: [] });
      return originalFetch(input, init);
    }));
    renderRoute("/settlement-review");
    fireEvent.click(await screen.findByRole("button", { name: "Review payout 11700253" }));
    fireEvent.click(await screen.findByRole("button", { name: "Check bank receipt" }));
    expect(await screen.findByText("No matching bank transaction found in Odoo.")).toBeInTheDocument();
    expect(screen.getByText(/does not connect to your bank/)).toBeInTheDocument();
    expect(screen.getByText(/Accounting → the receiving bank journal → Import file/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Verify this receipt" })).toBeDisabled();
    expect(screen.queryByText("Bank receipt verified")).not.toBeInTheDocument();
  });

  it("opens settlement reports from the review workspace", async () => {
    renderRoute("/settlement-review");

    fireEvent.click(await screen.findByText("More", { selector: "summary" }));
    fireEvent.click(screen.getByRole("button", { name: "View reports" }));

    const dialog = await screen.findByRole("dialog", { name: "Settlement reports" });
    expect(dialog).toBeInTheDocument();
    expect(screen.getByText("Settlements in view")).toBeInTheDocument();
  });

  it("requires explicit confirmation and current evidence before posting", async () => {
    renderRoute("/settlement-review");
    fireEvent.click(await screen.findByRole("button", { name: "Review payout 11699871" }));
    expect(await screen.findByRole("heading", { name: "Review payout", level: 1 })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Post to Odoo/ }));
    const dialog = await screen.findByRole("dialog", { name: "Post this payout to Odoo?" });
    const calls = (fetch as unknown as ReturnType<typeof vi.fn>).mock.calls;
    expect(calls.some(([,init]) => init?.method === "POST")).toBe(false);
    fireEvent.click(within(dialog).getByRole("button", { name: "Confirm & post" }));
    await waitFor(() => {
      const call = calls.find(([input,init]) => String(input).includes("/finance/settlements/paystack/11699871/post-to-odoo") && init?.method === "POST");
      expect(call).toBeTruthy();
      expect(String(call?.[0])).toContain("merchant_account_id=1798421");
      expect(JSON.parse(String(call?.[1]?.body))).toEqual({ review_token: "current-review-clean" });
    });
  });

  it("lets admins configure free delivery without code changes", async () => {
    renderRoute("/settings");

    fireEvent.click(await screen.findByRole("button", { name: /Free delivery/ }));

    expect(await screen.findByRole("heading", {name:"Free delivery & discounts"})).toBeInTheDocument();
    expect(screen.queryByDisplayValue("Free delivery threshold")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Add campaign" }));
    fireEvent.change(await screen.findByLabelText("Campaign name"), {target:{value:"Free delivery threshold"}});
    expect(screen.getByRole("button", { name: "On" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Off" })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "On" }));
    fireEvent.click(screen.getByRole("button", { name: "Save campaign" }));

    await waitFor(() => {
      const calls = (fetch as unknown as ReturnType<typeof vi.fn>).mock.calls;
      const saveCall = calls.find(([input, init]) => String(input).endsWith("/settings/free-delivery-policy") && init?.method === "PATCH");
      expect(saveCall).toBeTruthy();
      expect(JSON.parse(String(saveCall?.[1]?.body))).toMatchObject({
        store_code: "trr",
        channel_code: "woocommerce",
        is_enabled: true,
        threshold_amount: "120000.00",
        currency_code: "NGN",
      });
    });
  });

  it("shows the login page when there is no active session", async () => {
    installFetchMock(null);

    renderRoute("/");

    expect(await screen.findByRole("heading", { name: "Run order work from one clean queue." })).toBeInTheDocument();
  });

  it("lets read-only productivity users view scorecards without edit controls", async () => {
    installFetchMock({ ...fullAccessUser, permissions: ["productivity.read"], role_codes: ["order_processor"] });

    renderRoute("/productivity");

    expect(await screen.findByRole("heading", { name: "Productivity", level: 1 })).toBeInTheDocument();
    expect(await screen.findByText("Order Accuracy")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Edit targets" })).not.toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Daily targets" })).not.toBeInTheDocument();
  });

  it("keeps the header print action wired to the backend route", async () => {
    installFetchMock(fullAccessUser, queueWithItem, { ...orderDetail, current_status: "needs_printing" });
    renderRoute("/orders");

    fireEvent.click(await screen.findByText("BB-100"));
    expect((await screen.findAllByText("Ada Buyer")).length).toBeGreaterThanOrEqual(1);

    fireEvent.click(screen.getByRole("button", { name: "Print slip" }));

    await waitFor(() => {
      const calls = (fetch as unknown as ReturnType<typeof vi.fn>).mock.calls;
      const packingSlipCall = calls.find(([input]) => String(input).endsWith("/orders/packing-slips/pdf"));
      expect(packingSlipCall).toBeTruthy();
      expect(JSON.parse(String((packingSlipCall?.[1] as RequestInit).body))).toMatchObject({
        order_operation_ids: [orderId],
        packing_slip_format: "a4",
      });
    });
  });

  it("keeps the 4x6 packing label action wired to the backend route", async () => {
    installFetchMock(fullAccessUser, queueWithItem, { ...orderDetail, current_status: "needs_printing" });
    renderRoute("/orders");

    fireEvent.click(await screen.findByText("BB-100"));
    expect((await screen.findAllByText("Ada Buyer")).length).toBeGreaterThanOrEqual(1);

    fireEvent.click(screen.getByRole("button", { name: "Print 4x6 label" }));

    await waitFor(() => {
      const calls = (fetch as unknown as ReturnType<typeof vi.fn>).mock.calls;
      const packingSlipCall = calls.find(([input]) => String(input).endsWith("/orders/packing-slips/pdf"));
      expect(packingSlipCall).toBeTruthy();
      expect(JSON.parse(String((packingSlipCall?.[1] as RequestInit).body))).toMatchObject({
        order_operation_ids: [orderId],
        packing_slip_format: "thermal_4x6",
      });
    });
  });

  it("keeps the header QC action wired to the backend route", async () => {
    installFetchMock(fullAccessUser, queueWithItem, { ...orderDetail, attempt_number: 2, current_status: "picked", print_batch_ids: ["print-batch-1"] });
    renderRoute("/orders");

    fireEvent.click(await screen.findByText("BB-100"));
    expect((await screen.findAllByText("Ada Buyer")).length).toBeGreaterThanOrEqual(1);

    await waitFor(() => expect(screen.getByRole("button", { name: "Mark as QC" })).toBeEnabled());
    fireEvent.click(screen.getByRole("button", { name: "Mark as QC" }));

    await waitFor(() => {
      const calls = (fetch as unknown as ReturnType<typeof vi.fn>).mock.calls.map(([input]) => String(input));
      expect(calls.some((url) => url.endsWith(`/orders/${orderId}/mark-ready`))).toBe(true);
      const call = (fetch as unknown as ReturnType<typeof vi.fn>).mock.calls.find(([input]) => String(input).endsWith(`/orders/${orderId}/mark-ready`));
      expect(JSON.parse(String(call?.[1].body)).expected_attempt).toBe(2);
    });
  });

  it("renders fulfillment as summary-only without dispatch controls", async () => {
    const unassignedDetail = { ...orderDetail, current_status: "ready", assignments: [] };
    installFetchMock(fullAccessUser, queueWithItem, unassignedDetail);
    renderRoute(`/orders/${orderId}`);

    expect((await screen.findAllByText("Ada Buyer")).length).toBeGreaterThanOrEqual(1);
    expect(screen.getByRole("heading", { name: "Fulfillment" })).toBeInTheDocument();
    expect(screen.getByText("Service")).toBeInTheDocument();
    expect(screen.getByText("Zone code")).toBeInTheDocument();
    expect(screen.queryByText("Fulfillment path")).not.toBeInTheDocument();
    expect(screen.queryByText("Delivery option")).not.toBeInTheDocument();
    expect(screen.queryByText("Logistics dispatch")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Assign FEZ" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Assign provider" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Start delivery" })).not.toBeInTheDocument();
  });

  it("keeps queue date, service-level, order export, and quick-pick controls available", async () => {
    installFetchMock(fullAccessUser, queueWithItem, { ...orderDetail, attempt_number: 2 });
    renderRoute("/orders");

    expect(await screen.findByRole("button", { name: /Quick pick scan/i })).toBeInTheDocument();
    expect(await screen.findByText("Service: All")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Export selected/i })).toBeDisabled();
    expect(screen.getByLabelText("From")).toBeInTheDocument();
    expect(screen.getByLabelText("To")).toBeInTheDocument();

    fireEvent.click(screen.getByLabelText("Select all on this page"));
    fireEvent.click(screen.getByText("More actions"));
    expect(screen.getAllByRole("button", { name: /Print selected/i }).every(button => !button.hasAttribute("disabled"))).toBe(true);
    expect(screen.getByRole("button", { name: /Print 4x6 labels/i })).toBeEnabled();
    fireEvent.click(screen.getByRole("button", { name: "Clear selection" }));

    fireEvent.click(screen.getByRole("button", { name: /Quick pick scan/i }));
    fireEvent.change(screen.getByPlaceholderText("Paste or scan Cart Titan order UUID"), { target: { value: orderId } });
    fireEvent.click(screen.getByRole("button", { name: "Mark picked" }));

    await waitFor(() => {
      const calls = (fetch as unknown as ReturnType<typeof vi.fn>).mock.calls.map(([input]) => String(input));
      expect(calls.some((url) => url.endsWith(`/orders/${orderId}/mark-picked`))).toBe(true);
      const call = (fetch as unknown as ReturnType<typeof vi.fn>).mock.calls.find(([input]) => String(input).endsWith(`/orders/${orderId}/mark-picked`));
      expect(JSON.parse(String(call?.[1].body)).expected_attempt).toBe(2);
    });
  });

  it("blocks bulk first-print attempts outside the printable order states", () => {
    expect(getPrintBlockReason({ ...queueItem, current_status: "needs_printing", print_batch_count: 0 })).toBe("");
    expect(getPrintBlockReason({ ...queueItem, current_status: "ready", print_batch_count: 0 })).toBe("");
    expect(getPrintBlockReason({ ...queueItem, current_status: "ready_to_pack", print_batch_count: 1 })).toBe("");
    expect(getPrintBlockReason({ ...queueItem, current_status: "ready_to_pack", print_batch_count: 0 })).toMatch(/Only Needs Printing orders/);
    expect(getPrintBlockReason({ ...queueItem, current_status: "completed", print_batch_count: 1 })).toBe("Closed orders cannot be printed.");
  });

  it("only shows bulk QC actions for picked order selections", async () => {
    const readyToPackQueue = {
      ...queueWithItem,
      items: [{ ...queueItem, current_status: "ready_to_pack", bucket: "ready_to_pack" }],
    };
    installFetchMock(fullAccessUser, readyToPackQueue);
    const { unmount } = renderRoute("/orders");

    expect(await screen.findByText("BB-100")).toBeInTheDocument();
    fireEvent.click(screen.getByLabelText("Select all on this page"));
    fireEvent.click(screen.getByText("More actions"));
    expect(await screen.findByRole("button", { name: "Mark picked (1)" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "QC passed" })).not.toBeInTheDocument();

    unmount();
    cleanup();

    const pickedQueue = {
      ...queueWithItem,
      items: [{ ...queueItem, current_status: "picked", bucket: "picked" }],
    };
    installFetchMock(fullAccessUser, pickedQueue);
    renderRoute("/orders");

    expect(await screen.findByText("BB-100")).toBeInTheDocument();
    fireEvent.click(screen.getByLabelText("Select all on this page"));
    fireEvent.click(screen.getByText("More actions"));
    expect(screen.queryByRole("button", { name: "Mark picked" })).not.toBeInTheDocument();
    expect(await screen.findByRole("button", { name: "QC passed (1)" })).toBeInTheDocument();
    fireEvent.click(screen.getByText("Other workflow actions"));
    expect(screen.getByRole("button", { name: "Return for rework (1)" })).toBeInTheDocument();
  });

  it("keeps logistics bulk select and export controls available", async () => {
    installFetchMock(fullAccessUser, queueWithItem);
    renderRoute("/logistics");

    expect(await screen.findByRole("heading", { name: "Logistics", level: 1 })).toBeInTheDocument();
    expect(await screen.findByText("BB-100")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Export selected/i })).toBeDisabled();

    fireEvent.click(screen.getByLabelText("Select all on this page"));

    expect(screen.getByRole("button", { name: /Export selected \(1\)/i })).toBeEnabled();
    expect(screen.getByLabelText("Select BB-100")).toBeChecked();
  });

  it("combines the logistics Provider filter with existing filters and resets pagination", async () => {
    installFetchMock(fullAccessUser, {
      ...queueWithItem,
      provider_filters: [
        { key: "unassigned", label: "Unassigned" },
        { key: "fez", label: "FEZ" },
        { key: "island_only", label: "Island Only" },
      ],
    });
    const { router } = renderRoute("/logistics?bucket=ready&fulfillment=delivery&service_level=standard&route_filter=lagos_mainland&date_from=2026-10-01&date_to=2026-10-28&offset=100");
    const provider = (await screen.findByText("Provider: All")).closest("details")!;
    fireEvent.click(within(provider).getByText("Provider: All"));
    fireEvent.click(within(provider).getByLabelText("FEZ"));

    await waitFor(() => {
      const params = new URLSearchParams(router.state.location.search);
      expect(params.get("provider_filter")).toBe("fez");
      expect(params.has("offset")).toBe(false);
      expect(params.get("route_filter")).toBe("lagos_mainland");
      expect(params.get("fulfillment")).toBe("delivery");
      expect(params.get("service_level")).toBe("standard");
      expect(params.get("date_from")).toBe("2026-10-01");
      expect(params.get("date_to")).toBe("2026-10-28");
      const calls = (fetch as unknown as ReturnType<typeof vi.fn>).mock.calls.map(([input]) => new URL(String(input), "http://localhost"));
      expect(calls.some(url => url.pathname.endsWith("/deliveries") && url.searchParams.get("provider_filter") === "fez" && url.searchParams.get("route_filter") === "lagos_mainland")).toBe(true);
    });
    fireEvent.click(within(provider).getByLabelText("Unassigned"));
    await waitFor(() => expect(new URLSearchParams(router.state.location.search).get("provider_filter")).toBe("fez,unassigned"));
    fireEvent.click(within(provider).getByRole("button", { name: "All" }));
    await waitFor(() => {
      const params = new URLSearchParams(router.state.location.search);
      expect(params.has("provider_filter")).toBe(false);
      expect(params.get("route_filter")).toBe("lagos_mainland");
      expect(params.get("date_from")).toBe("2026-10-01");
    });
  });

  it("keeps orders search and filters in the table column beside the queue rail", async () => {
    installFetchMock(fullAccessUser, {
      ...queueWithItem,
      buckets: queueWithItem.buckets.map((bucket) =>
        bucket.key === "needs_printing"
          ? { ...bucket, owner_roles: ["OP"], allowed_actions: ["Print slip", "Batch print"] }
          : bucket,
      ),
    });
    const { container } = renderRoute("/orders");

    expect(await screen.findByRole("heading", { name: "Orders", level: 1 })).toBeInTheDocument();
    expect(await screen.findByText("BB-100")).toBeInTheDocument();
    const queueLayout = container.querySelector('[data-route="orders"] .queue-layout');
    const queueRail = queueLayout?.querySelector(".queue-rail");
    const queueMain = queueLayout?.querySelector(".order-queue-main");
    const queueControls = queueMain?.querySelector(".queue-controls");
    expect(container.querySelector('[data-route="orders"] .orders-metric-grid')).not.toBeInTheDocument();
    expect(queueRail).toBeInTheDocument();
    expect(queueMain).toBeInTheDocument();
    expect(queueControls).toBeInTheDocument();
    expect(screen.getByText("Fulfillment: All")).toBeInTheDocument();
    expect(screen.getByText("Service: All")).toBeInTheDocument();
    expect(queueLayout?.firstElementChild).toBe(queueRail);
    expect(queueLayout?.children[1]).toBe(queueMain);
    expect(queueMain?.firstElementChild).toBe(queueControls);
    const tableCard = queueMain?.querySelector(".table-card");
    const pagination = queueMain?.querySelector(".table-pagination");
    expect(container.querySelector(".queue-bucket-guide")).not.toBeInTheDocument();
    expect(screen.queryByText("Owners")).not.toBeInTheDocument();
    expect(screen.queryByText("Can do")).not.toBeInTheDocument();
    expect(screen.queryByText("Print slip, Batch print")).not.toBeInTheDocument();
    expect(tableCard).toBeInTheDocument();
    expect(pagination).toBeInTheDocument();
    expect(tableCard?.nextElementSibling).toBe(pagination);
  });

  it("keeps the queue shell mounted while switching buckets", async () => {
    const nextQueue = deferred<Response>();
    let ordersRequestCount = 0;

    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = new URL(String(input), "http://127.0.0.1:8000");
        const path = url.pathname.startsWith("/api/") ? url.pathname.slice(4) : url.pathname;
        if (path === "/auth/me") return response(fullAccessUser);
        if (path === "/overview") return response({ ready_to_pack: 0, picked: 0, ready: 0, in_progress: 0, needs_attention: 0, overdue_summary: { total: 0, items: [] } });
        if (path === "/orders") {
          ordersRequestCount += 1;
          if (ordersRequestCount === 1) return response(queueWithItem);
          return nextQueue.promise;
        }
        return response({});
      }),
    );
    const { container } = renderRoute("/orders");

    expect(await screen.findByText("BB-100")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Ready to Pack/i }));

    await waitFor(() => expect(ordersRequestCount).toBe(2));
    expect(container.querySelector('[data-route="orders"] .queue-rail')).toBeInTheDocument();
    expect(container.querySelector('[data-route="orders"] .table-card-refreshing')).toBeInTheDocument();
    expect(screen.queryByText("Fetching current operational truth")).not.toBeInTheDocument();

    nextQueue.resolve(response({ ...queueWithItem, items: [], total: 0, offset: 0 }));
  });

  it("closes queue filter dropdowns when clicking outside", async () => {
    installFetchMock(fullAccessUser, queueWithItem);
    const { container } = renderRoute("/orders");

    await screen.findByText("Fulfillment: All");
    fireEvent.click(container.querySelector(".filter-dropdown summary") as Element);
    const dropdown = container.querySelector(".filter-dropdown");
    expect(dropdown).toHaveAttribute("open");

    fireEvent.pointerDown(document.body);

    await waitFor(() => expect(dropdown).not.toHaveAttribute("open"));
  });

  it("opens order detail as a routed full page, not a drawer", async () => {
    installFetchMock(fullAccessUser, queueWithItem);
    const { container, router } = renderRoute("/orders");

    fireEvent.click(await screen.findByText("BB-100"));

    await waitFor(() => expect(router.state.location.pathname).toBe("/orders/11111111-1111-1111-1111-111111111111"));
    expect((await screen.findAllByText("Ada Buyer")).length).toBeGreaterThanOrEqual(1);
    expect(container.querySelector(".ct-order-detail-page")).toBeInTheDocument();
    expect(container.querySelector(".ct-order-detail-page-body")).toBeInTheDocument();
    expect(container.querySelector(".ct-order-detail-side")).toBeInTheDocument();
    expect(screen.getByText("Workflow state")).toBeInTheDocument();
    expect(screen.getByText("Payment evidence")).toBeInTheDocument();
    expect(screen.getAllByText("Packing slip").length).toBeGreaterThanOrEqual(2);
    expect(screen.getAllByText("Fulfillment").length).toBeGreaterThanOrEqual(2);
    expect(screen.getAllByText("Customer").length).toBeGreaterThanOrEqual(1);
    expect(container.querySelector(".ct-id-title-row .order-detail-copy-btn")).toBeInTheDocument();
    expect(container.querySelector(".ct-id-meta .order-detail-copy-btn")).not.toBeInTheDocument();
    const main = container.querySelector(".ct-order-detail-main");
    const side = container.querySelector(".ct-order-detail-side");
    const sectionOrder = Array.from(main?.children || []).map((node) => (node as HTMLElement).id).filter(Boolean);
    expect(sectionOrder.slice(0, 6)).toEqual(["sec-workflow", "sec-items", "sec-payment", "sec-comms", "sec-feedback", "sec-finance"]);
    expect(main?.querySelector("#sec-comms")).toBeInTheDocument();
    expect(side?.querySelector("#sec-fulfillment")).toBeInTheDocument();
    expect(container.querySelector(".ct-order-drawer")).not.toBeInTheDocument();
  });

  it("keeps order actions focused on direct operational actions", async () => {
    installFetchMock(fullAccessUser, queueWithItem, { ...orderDetail, print_batch_ids: ["print-batch-1"] });
    renderRoute(`/orders/${orderId}`);

    expect((await screen.findAllByText("Ada Buyer")).length).toBeGreaterThanOrEqual(1);
    fireEvent.click(screen.getByLabelText("Order actions"));

    expect(screen.getByRole("button", { name: "Reprint slip" })).toBeInTheDocument();
    expect(screen.queryByText("Packing slip tools")).not.toBeInTheDocument();
    expect(screen.queryByText("Finance note")).not.toBeInTheDocument();
    expect(screen.queryByText("Manual payment review exception")).not.toBeInTheDocument();
  });

  it("renders source reconciliation timeline reasons as plain English", async () => {
    installFetchMock(fullAccessUser, queueWithItem, orderDetail, [
      {
        source: "ymir_ingest",
        event_type: "source_reconciliation_required",
        occurred_at: "2026-09-02T18:06:26Z",
        actor: "ymir_ingest",
        note: "missing_positive_quantity_line_items, missing_positive_line_total, zero_order_total",
      },
    ]);

    renderRoute(`/orders/${orderId}`);

    expect(await screen.findByText("Source reconciliation required")).toBeInTheDocument();
    expect(screen.getByText("No item on the order has a quantity greater than zero.; No item on the order has a positive line total.; The order total received from Woo is zero.")).toBeInTheDocument();
    expect(screen.queryByText(/missing_positive_quantity_line_items/)).not.toBeInTheDocument();
  });

  it("shows when source reconciliation was resolved after an earlier invalid source snapshot", async () => {
    installFetchMock(fullAccessUser, queueWithItem, orderDetail, [
      {
        source: "ymir_ingest",
        event_type: "source_reconciliation_resolved",
        occurred_at: "2026-09-14T01:17:43Z",
        actor: "ymir_ingest",
        note: "Commercial snapshot is now valid.",
      },
      {
        source: "ymir_ingest",
        event_type: "source_reconciliation_required",
        occurred_at: "2026-09-14T01:17:43Z",
        actor: "ymir_ingest",
        note: "missing_positive_quantity_line_items, missing_positive_line_total",
      },
    ]);

    renderRoute(`/orders/${orderId}`);

    expect(await screen.findByText("Source reconciliation resolved")).toBeInTheDocument();
    expect(screen.getByText("Commercial snapshot is now valid.")).toBeInTheDocument();
    expect(screen.getByText("Resolved automatically. Current Cart lines and totals are valid. Original issue: No item on the order has a quantity greater than zero.; No item on the order has a positive line total.")).toBeInTheDocument();
  });

  it("shows pickup proof on collected pickup order detail pages", async () => {
    const pickupDetail = {
      ...orderDetail,
      current_status: "pickup_completed",
      fulfillment_method_code: "store_pickup",
      route_name: "Lekki store pickup",
      pickup_location_label: "Lekki store",
    };
    installFetchMock(fullAccessUser, queueWithItem, pickupDetail, [
      {
        source: "workflow",
        event_type: "pickup_completed",
        occurred_at: "2026-09-04T08:14:22Z",
        actor: "ops@example.com",
        from_status: "ready",
        to_status: "pickup_completed",
        note: "Picked up by Abby Olanike · Released by BuyBetter Cart Titan Staging Admin · Pickup confirmation accepted by recipient · ID checked",
      },
    ]);

    renderRoute(`/orders/${orderId}`);

    expect(await screen.findByText("Pickup proof")).toBeInTheDocument();
    expect(screen.getByText("Picked up at")).toBeInTheDocument();
    expect(screen.getByText("Abby Olanike")).toBeInTheDocument();
    expect(screen.getByText("BuyBetter Cart Titan Staging Admin")).toBeInTheDocument();
    expect(screen.getByText("Accepted by recipient")).toBeInTheDocument();
    expect(screen.getByText("ID checked")).toBeInTheDocument();
  });

  it("renders routed pages inside the desktop app shell", async () => {
    const { container } = renderRoute("/orders");

    expect(await screen.findByRole("heading", { name: "Orders", level: 1 })).toBeInTheDocument();
    const shell = container.querySelector(".ct-app");
    expect(shell).toBeInTheDocument();
    expect(shell?.querySelector(".ct-sidebar")).toBeInTheDocument();
    expect(shell?.querySelector(".ct-topbar")).toBeInTheDocument();
    expect(shell?.querySelector(".ct-scroll")).toBeInTheDocument();
  });

  it("shows settlement batches as a direct finance sidebar destination", async () => {
    const { container } = renderRoute("/finance-review?tab=settlements");

    expect(await screen.findByRole("heading", { name: "Settlements", level: 1 })).toBeInTheDocument();
    expect(container.querySelector('.settlements-workspace')).toBeInTheDocument();
    const sidebar = container.querySelector(".ct-sidebar");
    expect(sidebar).toBeInTheDocument();
    expect(within(sidebar as HTMLElement).getByRole("button", { name: /Settlement batches/i })).toHaveClass("is-active");
  });

it("lets an admin save a locker rate directly from Settings", async () => {
  renderRoute("/settings");
  fireEvent.click(await screen.findByRole("button", { name: /Pickup & locker prices/ }));
  fireEvent.click(await screen.findByRole("button", { name: /AP Filling Station, Apo/ }));
  fireEvent.change(await screen.findByLabelText("Customer charge (₦)"), { target: { value: "3600" } });
  fireEvent.click(screen.getByRole("button", { name: "Save price" }));
  await waitFor(() => {
    const calls = vi.mocked(fetch).mock.calls;
    const patch = calls.find(([input, init]) => String(input).endsWith("/settings/pricing-rules/apo-price") && init?.method === "PATCH");
    expect(patch).toBeTruthy();
    expect(JSON.parse(String(patch?.[1]?.body))).toEqual({ customer_charge_amount: "3600.00" });
    expect(calls.some(([input]) => /pricing-rules.*\/(submit|approve|reject)$/.test(String(input)))).toBe(false);
  });
  expect(screen.queryByRole("button", { name: "Approve" })).not.toBeInTheDocument();
});

});
