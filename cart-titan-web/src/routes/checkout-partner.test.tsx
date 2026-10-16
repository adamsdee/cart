import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";
import { OperationalQueueRoute } from "./orders/OperationalQueueRoute";
import { OrderDetailPanel } from "./orders/OrderDetailPanel";

vi.mock("../shared/auth/AuthContext", () => ({ useAuth: () => ({ user: { permissions: [] } }) }));
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });
const row = { id: "order-1", external_order_ref: "543283", customer_name: "Test buyer", channel_code: "ECOM",
  route_code: "standard_delivery", fulfillment_method_code: "provider_delivery", fulfillment_label: "Delivery",
  current_status: "needs_printing", payment_state: "cleared", item_count: 1, order_total_amount: "74601",
  checkout_delivery_charge_amount: "6500", latest_operational_event_at: "2026-10-14T04:51:08Z",
  latest_provider_code: "abc", latest_provider_name: "ABC Logistics", is_actionable: true, bucket: "needs_printing" };
const wrap = (element: React.ReactNode) => render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><MemoryRouter>{element}</MemoryRouter></QueryClientProvider>);
const response = (data: unknown) => new Response(JSON.stringify(data), { status: 200 });

it.each(["orders", "logistics"] as const)("shows checkout courier in the %s queue", async kind => {
  vi.stubGlobal("fetch", vi.fn(async () => response({ items: [row], buckets: [], total: 1, limit: 25, offset: 0 })));
  wrap(<OperationalQueueRoute kind={kind} />);
  const order = await screen.findByText("543283");
  expect(screen.getByRole("columnheader", { name: "Logistics partner" })).toBeInTheDocument();
  expect(within(order.closest("tr")!).getByText("ABC Logistics")).toBeInTheDocument();
});

it("shows unassigned orders honestly", async () => {
  vi.stubGlobal("fetch", vi.fn(async () => response({ items: [{ ...row, latest_provider_code: null, latest_provider_name: null }], buckets: [], total: 1, limit: 25, offset: 0 })));
  wrap(<OperationalQueueRoute kind="orders" />);
  expect(await screen.findByText("Not assigned")).toBeInTheDocument();
});

it("shows the saved checkout assignment in order fulfillment details", async () => {
  const detail = { ...row, customer_name_snapshot: "Test buyer", storefront_code: "woocommerce", currency_code: "NGN", lines: [],
    delivery_address_line_1: "Selected address", delivery_state: "DE", delivery_country: "NG", delivery_area_code: "de_standard_delivery", state_code: "DE", coverage_code: "interstate",
    assignments: [{ id: "assignment-1", provider_code: "abc", provider_name: "ABC Logistics", assignment_status: "selected_at_checkout", assigned_by: "woo_checkout" }],
    resolutions: [], payment_snapshots: [], print_batch_ids: [], reconciliation_block_reasons: [] };
  vi.stubGlobal("fetch", vi.fn(async (url: string) => response(url.endsWith("/order-1") ? detail : url.endsWith("/timeline") ? [] : url.endsWith("/source-truth") ? { available: false } : { items: [], notifications: [] })));
  wrap(<OrderDetailPanel orderId="order-1" routeKind="orders" onClose={() => {}} />);
  expect(await screen.findByText("ABC Logistics")).toBeInTheDocument();
  expect(screen.getByText("Logistics partner")).toBeInTheDocument();
});
