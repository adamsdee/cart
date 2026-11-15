import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, useLocation } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";
import type { OrderDetail } from "../../shared/api/types";
import { OrderDetailPanel } from "./OrderDetailPanel";

const access = vi.hoisted(() => ({ permissions: ["queue.read", "order.read", "provider.assign", "handover.record", "print_batch.create"] }));
vi.mock("../../shared/auth/AuthContext", () => ({ useAuth: () => ({ user: access }) }));
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });
const detail: OrderDetail = {
  id: "order-id", external_order_ref: "554043", storefront_code: "woo", channel_code: "ECOM",
  route_code: "standard_delivery", fulfillment_method_code: "provider_delivery", service_level_code: "standard",
  coverage_code: "lagos_island", current_status: "ready", payment_state: "cleared", is_actionable: true,
  customer_name_snapshot: "Test buyer", currency_code: "NGN", order_total_amount: "1000",
  reconciliation_block_reasons: [], approved_zero_value_exception: false,
  lines: [], assignments: [], resolutions: [], payment_snapshots: [], print_batch_ids: [],
};
const selected = { id: "checkout-id", provider_code: "fez_interstate", provider_name: "Fez Interstate",
  provider_mode: "manual_update", assignment_status: "selected_at_checkout", provider_reference: null,
  estimated_delivery_cost_amount: null, actual_delivery_cost_amount: null, assigned_at: "2026-11-14T10:00:00Z", note: null };
function Location() { const location = useLocation(); return <output data-testid="location">{location.pathname}{location.search}</output>; }
function mount(overrides: Partial<OrderDetail> = {}, actions: Record<string, string | null> = { assign: null, handover: "Assign a provider first" }) {
  const order = { ...detail, ...overrides };
  const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
    const path = String(input);
    const data = path.endsWith("/eligibility") ? { items: [{ id: order.id, actions }] }
      : path.endsWith("/timeline") ? [] : path.endsWith("/source-truth") ? { status: "unavailable" }
      : path.endsWith("/customer-comms") ? { status: "unavailable" }
      : path.endsWith("/order-id") ? order : { items: [] };
    return new Response(JSON.stringify(data), { status: 200 });
  });
  vi.stubGlobal("fetch", fetchMock);
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } })}>
    <MemoryRouter initialEntries={["/orders/order-id"]}><Location /><OrderDetailPanel orderId="order-id" routeKind="orders" variant="page" onClose={() => {}} /></MemoryRouter>
  </QueryClientProvider>);
  return fetchMock;
}

it("offers assignment before handover and opens the existing filtered Logistics queue", async () => {
  const fetchMock = mount();
  const button = await screen.findByRole("button", { name: "Assign partner" });
  await waitFor(() => expect(button).toBeEnabled());
  expect(screen.queryByRole("button", { name: "Mark as handed over" })).not.toBeInTheDocument();
  fireEvent.click(button);
  expect(screen.getByTestId("location")).toHaveTextContent("/logistics?bucket=ready&search=554043");
  expect(fetchMock.mock.calls.every(([url]) => !String(url).includes("/handover"))).toBe(true);
});

it("keeps the approved interstate checkout selection and shows its partner in the header", async () => {
  mount({ assignments: [selected] }, { assign: "Provider already assigned", handover: null });
  await waitFor(() => expect(screen.getByRole("button", { name: "Mark as handed over" })).toBeEnabled());
  expect(document.querySelector(".ct-chip-strip")).toHaveTextContent("Partner: Fez Interstate");
  expect(document.querySelector(".ct-chip-strip")).not.toHaveTextContent("Source synced");
  expect(screen.queryByRole("button", { name: "Replace partner" })).not.toBeInTheDocument();
});

it("allows eligible handover without requiring a recorded print", async () => {
  mount({ assignments: [{ ...selected, provider_code: "fez", provider_name: "Fez Logistics", assignment_status: "assigned" }] }, { assign: "Provider already assigned", handover: null });
  await waitFor(() => expect(screen.getByRole("button", { name: "Mark as handed over" })).toBeEnabled());
  expect(document.querySelector(".ct-chip-strip")).toHaveTextContent("Fez Logistics");
});

it("keeps handover disabled when a separate hold prevents replacement", async () => {
  mount({ assignments: [selected] }, { assign: "Payment hold", handover: "Payment hold" });
  await waitFor(() => expect(screen.getByRole("button", { name: "Mark as handed over" })).toHaveAttribute("title", "Payment hold"));
  expect(screen.getByRole("button", { name: "Mark as handed over" })).toBeDisabled();
});

it("keeps store pickup out of partner assignment and delivery handover", async () => {
  mount({ fulfillment_method_code: "store_pickup", service_level_code: "pickup", route_code: "surulere_pickup" }, { pickup_arrival: null });
  await screen.findByRole("heading", { name: "Workflow state" });
  expect(screen.queryByRole("button", { name: "Assign partner" })).not.toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Mark as handed over" })).not.toBeInTheDocument();
  expect(document.querySelector(".ct-chip-strip")).not.toHaveTextContent("Fez");
});
