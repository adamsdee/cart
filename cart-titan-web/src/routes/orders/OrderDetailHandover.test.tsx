import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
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
Object.defineProperty(HTMLDialogElement.prototype, "showModal", { configurable: true, value() { this.setAttribute("open", ""); } });
Object.defineProperty(HTMLDialogElement.prototype, "close", { configurable: true, value() { this.removeAttribute("open"); } });
function mount(overrides: Partial<OrderDetail> = {}, actions: Record<string, string | null> = { assign: null, handover: "Assign a provider first" }, routeKind: "orders" | "logistics" = "orders", variant: "page" | "drawer" = "page") {
  let order = { ...detail, ...overrides };
  let currentActions = actions;
  const providers = [{ code: "fez", name: "Fez Logistics", mode: "sheet_update", matches_order: true }, { code: "abc", name: "ABC", mode: "manual_update", matches_order: false }];
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const path = String(input);
    if (path.endsWith("/actions/assign")) {
      const body = JSON.parse(String(init?.body));
      const provider = providers.find(p => p.code === body.provider_code)!;
      order = { ...order, assignments: [{ ...selected, id: "saved-assignment", provider_code: provider.code, provider_name: provider.name, assignment_status: "assigned" }] };
      currentActions = { assign: "Provider already assigned", handover: null };
      return new Response(JSON.stringify({ outcome: "updated", message: "Provider assigned" }), { status: 200 });
    }
    const data = path.endsWith("/eligibility") ? { items: [{ id: order.id, external_order_ref: order.external_order_ref, version: "revision-1", actions: currentActions, providers }] }
      : path.endsWith("/timeline") ? [] : path.endsWith("/source-truth") ? { status: "unavailable" }
      : path.endsWith("/customer-comms") ? { status: "unavailable" }
      : path.endsWith("/order-id") ? order : { items: [] };
    return new Response(JSON.stringify(data), { status: 200 });
  });
  vi.stubGlobal("fetch", fetchMock);
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } })}>
    <MemoryRouter initialEntries={[`/${routeKind}/order-id`]}><Location /><OrderDetailPanel orderId="order-id" routeKind={routeKind} variant={variant} onClose={() => {}} /></MemoryRouter>
  </QueryClientProvider>);
  return fetchMock;
}

it.each([ ["orders", "page"], ["logistics", "page"], ["orders", "drawer"], ["logistics", "drawer"] ] as const)("opens assignment on the current %s %s without navigation", async (routeKind, variant) => {
  const fetchMock = mount({}, undefined, routeKind, variant);
  const button = await screen.findByRole("button", { name: "Assign partner" });
  await waitFor(() => expect(button).toBeEnabled());
  expect(screen.queryByRole("button", { name: "Mark as handed over" })).not.toBeInTheDocument();
  fireEvent.click(button);
  expect(await screen.findByRole("dialog", { name: "Assign delivery provider" })).toBeInTheDocument();
  expect(screen.getByTestId("location")).toHaveTextContent(`/${routeKind}/order-id`);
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


it("cancels assignment on the order without writing or navigating", async () => {
  const fetchMock = mount();
  const button = await screen.findByRole("button", { name: "Assign partner" });
  await waitFor(() => expect(button).toBeEnabled());
  fireEvent.click(button);
  const dialog = screen.getByRole("dialog", { name: "Assign delivery provider" });
  fireEvent.click(within(dialog).getByRole("button", { name: "Cancel" }));
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  expect(screen.getByTestId("location")).toHaveTextContent("/orders/order-id");
  expect(fetchMock.mock.calls.every(([url]) => !String(url).includes("/actions/"))).toBe(true);
});

it("assigns only this order through the existing audited flow and refreshes its next action", async () => {
  const fetchMock = mount();
  const button = await screen.findByRole("button", { name: "Assign partner" });
  await waitFor(() => expect(button).toBeEnabled());
  fireEvent.click(button);
  const dialog = screen.getByRole("dialog", { name: "Assign delivery provider" });
  expect(within(dialog).getByRole("button", { name: "Assign partner" })).toBeDisabled();
  fireEvent.change(within(dialog).getByLabelText("Delivery provider"), { target: { value: "fez" } });
  fireEvent.click(within(dialog).getByText("Review 1 orders & cost estimates"));
  fireEvent.change(within(dialog).getByLabelText("Estimated delivery cost (optional)"), { target: { value: "123.45" } });
  fireEvent.click(within(dialog).getByRole("button", { name: "Assign partner" }));
  const result = await screen.findByRole("dialog", { name: "Assignment result" });
  await waitFor(() => expect(within(result).getByText(/Finished: 1\/1/)).toBeInTheDocument());
  fireEvent.click(within(result).getByRole("button", { name: "Back to order" }));
  await waitFor(() => expect(screen.getByRole("button", { name: "Mark as handed over" })).toBeEnabled());
  expect(document.querySelector(".ct-chip-strip")).toHaveTextContent("Partner: Fez Logistics");
  expect(screen.getByTestId("location")).toHaveTextContent("/orders/order-id");
  const writes = fetchMock.mock.calls.filter(([url]) => String(url).includes("/actions/"));
  expect(writes).toHaveLength(1);
  expect(writes[0][0]).toBe("/api/workflow/order-id/actions/assign");
  expect(JSON.parse(String(writes[0][1]?.body))).toMatchObject({ provider_code: "fez", expected_version: "revision-1", estimated_delivery_cost_amount: "123.45" });
  expect(fetchMock.mock.calls.every(([url]) => !String(url).includes("/handover"))).toBe(true);
});

it("never substitutes handover when a concurrent assignment makes the detail stale", async () => {
  const fetchMock = mount({}, { assign: "Provider already assigned", handover: null });
  await waitFor(() => expect(screen.getByRole("button", { name: "Assign partner" })).toHaveAttribute("title", "Provider already assigned"));
  expect(screen.getByRole("button", { name: "Assign partner" })).toBeDisabled();
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  expect(fetchMock.mock.calls.every(([url]) => !String(url).includes("/actions/"))).toBe(true);
});
