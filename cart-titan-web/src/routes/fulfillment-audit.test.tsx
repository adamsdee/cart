import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";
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

const correction = {
  reason: "confirmed_checkout_delivery", woo_modified_gmt: "2026-10-14T10:01:02",
  before: { route_code: "lekki_pickup", pickup_location_code: "lekki_store", pickup_location_label: "Lekki Store Pickup", delivery_address_line_1: "16B Aliu Animashaun Avenue", delivery_address_line_2: "Lekki Phase 1", delivery_city: "Lagos", delivery_state: "LA", service_level_code: "pickup" },
  after: { route_code: "standard_delivery", pickup_location_code: null, pickup_location_label: null, delivery_address_line_1: "Alegbo by anterex road effurun", delivery_address_line_2: null, delivery_city: "Uvwie", delivery_state: "DE", service_level_code: "extended" },
};

const renderAudit = (note: string) => {
  const detail = { ...row, customer_name_snapshot: "Test buyer", storefront_code: "woocommerce", currency_code: "NGN", lines: [],
    delivery_address_line_1: "Selected address", delivery_state: "DE", delivery_country: "NG", delivery_area_code: "de_standard_delivery", state_code: "DE", coverage_code: "interstate",
    assignments: [{ id: "assignment-1", provider_code: "abc", provider_name: "ABC Logistics", assignment_status: "selected_at_checkout", assigned_by: "woo_checkout" }],
    resolutions: [], payment_snapshots: [], print_batch_ids: [], reconciliation_block_reasons: [] };
  vi.stubGlobal("fetch", vi.fn(async (url: string) => response(url.endsWith("/order-1") ? detail : url.endsWith("/timeline") ? [{ event_type: "checkout_fulfillment_corrected", occurred_at: "2026-10-16T12:00:00Z", actor: "System", note }] : url.endsWith("/source-truth") ? { available: false } : { items: [], notifications: [] })));
  wrap(<OrderDetailPanel orderId="order-1" routeKind="orders" onClose={() => {}} />);
};

it("explains the real checkout correction without exposing JSON", async () => {
  renderAudit(JSON.stringify(correction));
  expect(await screen.findByText("Fulfillment corrected from checkout")).toBeInTheDocument();
  expect(screen.getByText("Corrected to match the delivery option selected at checkout.")).toBeInTheDocument();
  expect(screen.getByText("Delivery route: Lekki Pickup → Standard Delivery")).toBeInTheDocument();
  expect(screen.getByText("Pickup location: Lekki Store Pickup → None")).toBeInTheDocument();
  expect(screen.getByText("Address line 1: 16B Aliu Animashaun Avenue → Alegbo by anterex road effurun")).toBeInTheDocument();
  expect(screen.getByText("City: Lagos → Uvwie")).toBeInTheDocument();
  expect(screen.getByText("State: LA → DE")).toBeInTheDocument();
  expect(screen.queryByText(JSON.stringify(correction))).not.toBeInTheDocument();
});

it("shows only recorded changes for a partial correction", async () => {
  renderAudit(JSON.stringify({ reason: "confirmed_checkout_delivery", before: { pickup_location_code: "lekki_store" }, after: { pickup_location_code: null } }));
  expect(await screen.findByText("Pickup location: Lekki Store → None")).toBeInTheDocument();
  expect(screen.queryByText(/Delivery route:/)).not.toBeInTheDocument();
});

it.each(["Older plain-text audit note", "{broken JSON", "null"])("keeps an unrecognized note readable without crashing: %s", async note => {
  renderAudit(note);
  expect(await screen.findByText(note)).toBeInTheDocument();
});
