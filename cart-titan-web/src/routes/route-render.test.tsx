import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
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
import { SettingsPage } from "./settings/SettingsPage";
import type { AuthUser, QueueResponse } from "../shared/api/types";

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
    "payment_verification.review",
    "refund.initiate",
    "refund.approve",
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
  fulfillment_label: "Delivery",
  current_status: "needs_printing",
  payment_state: "paid",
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
  items: [],
  total: 0,
  limit: 25,
  offset: 0,
};

const queueWithItem: QueueResponse = {
  ...emptyQueue,
  buckets: [{ key: "needs_printing", label: "Needs printing", count: 1, is_visible: true }],
  items: [queueItem],
  total: 1,
};

const orderDetail = {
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
  print_batch_ids: [],
};

const response = (payload: unknown, status = 200) =>
  new Response(JSON.stringify(payload), {
    status,
    headers: { "Content-Type": "application/json" },
  });

const installFetchMock = (user: AuthUser | null = fullAccessUser, queue: QueueResponse = emptyQueue) => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const url = new URL(String(input), "http://127.0.0.1:8000");
      if (url.pathname === "/auth/me") return user ? response(user) : response({ detail: "unauthorized" }, 401);
      if (url.pathname === "/overview") return response({ ready_to_pack: 0, picked: 0, ready: 0, in_progress: 0, needs_attention: 0, overdue_summary: { total: 0, items: [] } });
      if (url.pathname === "/orders" || url.pathname === "/deliveries") return response(queue);
      if (url.pathname === `/orders/${orderId}`) return response(orderDetail);
      if (url.pathname === `/orders/${orderId}/timeline`) return response([]);
      if (url.pathname === `/orders/${orderId}/customer-comms`) return response({ status: "ok", summary: { total_notifications: 0, sent: 0, pending: 0, processing: 0, failed: 0, suppressed: 0, retryable: 0 }, items: [] });
      if (url.pathname === "/orders/print-batches" && input && typeof input !== "string") return response({ status: "print_batch:test", order_operation_id: orderId });
      if (url.pathname.endsWith("/mark-ready") || url.pathname.endsWith("/handover") || url.pathname.endsWith("/mark-picked")) return response({ status: "ok", order_operation_id: orderId });
      if (url.pathname === "/exports/manifest") return response({ workspace: "exports", access_rule: "queue.read", items: [], message: "No exports yet." });
      if (url.pathname === "/productivity/kpis") return response({ metrics: [], kpis: [] });
      if (url.pathname === "/productivity/summary") return response({ start_date: "2026-08-26", end_date: "2026-08-26", day_count: 1, teams: [] });
      if (url.pathname.startsWith("/settings/")) return response({ items: [] });
      if (url.pathname === "/diagnostics/quote-audits") return response({ items: [], total: 0 });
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
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it.each([
    ["/", "Today in Cart Titan"],
    ["/orders", "Orders"],
    ["/logistics", "Logistics"],
    ["/productivity", "Team KPI performance"],
    ["/finance-review", "Finance review"],
    ["/exports", "Operational packets"],
    ["/customer-comms", "Order notification trace"],
    ["/settings", "Delivery partners"],
    ["/diagnostics", "Quote and integration audits"],
  ])("renders %s through the React shell", async (path, title) => {
    renderRoute(path);

    expect(await screen.findByRole("heading", { name: title, level: 1 })).toBeInTheDocument();
  });

  it("shows a blocked state when a user reaches a restricted route", async () => {
    installFetchMock({ ...fullAccessUser, permissions: ["queue.read"], role_codes: [] });

    renderRoute("/diagnostics");

    expect(await screen.findByText("Restricted workspace")).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByText("Quote and integration audits")).not.toBeInTheDocument());
  });

  it("shows the login page when there is no active session", async () => {
    installFetchMock(null);

    renderRoute("/");

    expect(await screen.findByRole("heading", { name: "Sign in" })).toBeInTheDocument();
  });

  it("keeps print, QC, and handover action flows wired to backend routes", async () => {
    installFetchMock(fullAccessUser, queueWithItem);
    renderRoute("/orders");

    fireEvent.click(await screen.findByText("BB-100"));
    expect(await screen.findByRole("heading", { name: "Ada Buyer" })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Print slip" }));
    fireEvent.click(screen.getByRole("button", { name: "QC passed" }));
    fireEvent.click(screen.getByRole("button", { name: "Handover" }));

    await waitFor(() => {
      const calls = (fetch as unknown as ReturnType<typeof vi.fn>).mock.calls.map(([input]) => String(input));
      expect(calls.some((url) => url.endsWith("/orders/print-batches"))).toBe(true);
      expect(calls.some((url) => url.endsWith(`/orders/${orderId}/mark-ready`))).toBe(true);
      expect(calls.some((url) => url.endsWith(`/deliveries/${orderId}/handover`))).toBe(true);
    });
  });

  it("opens order detail as a routed full page, not a drawer", async () => {
    installFetchMock(fullAccessUser, queueWithItem);
    const { container, router } = renderRoute("/orders");

    fireEvent.click(await screen.findByText("BB-100"));

    await waitFor(() => expect(router.state.location.pathname).toBe("/orders/11111111-1111-1111-1111-111111111111"));
    expect(await screen.findByRole("heading", { name: "Ada Buyer" })).toBeInTheDocument();
    expect(container.querySelector(".order-detail-page")).toBeInTheDocument();
    expect(container.querySelector(".order-detail-drawer")).not.toBeInTheDocument();
  });
});
