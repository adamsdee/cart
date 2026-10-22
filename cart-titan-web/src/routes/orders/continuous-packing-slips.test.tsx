import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";
import { AuthProvider } from "../../shared/auth/AuthContext";
import type { AuthUser, OrderDetail, QueueResponse } from "../../shared/api/types";
import { OrderDetailPanel } from "./OrderDetailPanel";
import { OrdersPage } from "./OrdersPage";

const fullAccessUser: AuthUser = {
  id: "user-1",
  email: "ops@example.com",
  name: "Ops User",
  role_codes: ["head_ops"],
  permissions: ["queue.read", "order.read", "print_batch.create"],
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


afterEach(() => { cleanup(); vi.restoreAllMocks(); vi.unstubAllGlobals(); });

const mount = (view: "single" | "batch", permissions = fullAccessUser.permissions) => {
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const path = new URL(String(input), "http://localhost").pathname.replace(/^\/api/, "");
    if (path === "/orders/packing-slips/pdf") return new Response("pdf", { headers: { "Content-Type": "application/pdf" } });
    const data = path === "/auth/me" ? { ...fullAccessUser, permissions }
      : path === "/orders" ? queueWithItem
      : path === `/orders/${orderId}` ? orderDetail
      : path.endsWith("/timeline") ? []
      : path.endsWith("/source-truth") ? { status: "unavailable", lines: [], mismatch_reasons: [] }
      : path.endsWith("/customer-comms") ? { status: "ok", items: [], summary: {} }
      : { items: [] };
    return new Response(JSON.stringify(data), { headers: { "Content-Type": "application/json" } });
  });
  vi.stubGlobal("fetch", fetchMock);
  URL.createObjectURL = vi.fn(() => "blob:roll-slip");
  URL.revokeObjectURL = vi.fn();
  vi.spyOn(window, "open").mockImplementation(() => null);
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(<QueryClientProvider client={client}><AuthProvider><MemoryRouter>
    {view === "single" ? <OrderDetailPanel orderId={orderId} routeKind="orders" onClose={() => {}} /> : <OrdersPage />}
  </MemoryRouter></AuthProvider></QueryClientProvider>);
  return fetchMock;
};

it.each(["single", "batch"] as const)("prints continuous paper through the %s action with existing print recording", async (view) => {
  const fetchMock = mount(view);
  if (view === "batch") fireEvent.click(await screen.findByLabelText("Select BB-100"));
  fireEvent.click(await screen.findByRole("button", { name: view === "single" ? "Print continuous slip" : "Print continuous slips" }));
  await waitFor(() => {
    const call = fetchMock.mock.calls.find(([input]) => String(input).endsWith("/orders/packing-slips/pdf"));
    expect(call).toBeTruthy();
    expect(JSON.parse(String(call?.[1]?.body))).toMatchObject({
      order_operation_ids: [orderId], packing_slip_format: "thermal_roll", record_print_batch: true,
    });
    expect(window.open).toHaveBeenCalledWith("blob:roll-slip", "_blank", "noopener,noreferrer");
  });
});

it("keeps continuous printing behind the existing print permission", async () => {
  mount("single", ["queue.read", "order.read"]);
  await screen.findAllByText("Ada Buyer");
  expect(screen.queryByRole("button", { name: "Print continuous slip" })).not.toBeInTheDocument();
});
