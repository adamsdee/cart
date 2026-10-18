import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";
import { OrderDetailPanel } from "./OrderDetailPanel";

vi.mock("../../shared/auth/AuthContext", () => ({ useAuth: () => ({ user: { permissions: [] } }) }));
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

const show = (status: string) => {
  const detail = { id: "order-1", external_order_ref: "handoff-fixture", storefront_code: "woocommerce", channel_code: "ECOM", route_code: "pickup", fulfillment_method_code: "store_pickup", current_status: "ready", payment_state: "cleared", currency_code: "NGN", order_total_amount: "1000", customer_name_snapshot: "Fixture", lines: [], assignments: [], resolutions: [], payment_snapshots: [], print_batch_ids: [], reconciliation_block_reasons: [], notification_handoffs: [{ id:"handoff-1", event_type:"pickup_ready", status, attempt_count:1 }] };
  const fetcher = vi.fn(async (url: string, _options?: RequestInit) => new Response(JSON.stringify(url.endsWith("/order-1") ? detail : url.endsWith("/timeline") ? [] : url.endsWith("/customer-comms") ? { status:"unavailable", items:[], unavailable_reason:"Temporarily offline" } : { available:false }), { status:200 }));
  vi.stubGlobal("fetch", fetcher);
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries:{retry:false} } })}><MemoryRouter><OrderDetailPanel orderId="order-1" routeKind="orders" onClose={() => {}} /></MemoryRouter></QueryClientProvider>);
  return fetcher;
};

it.each(["pending", "sending", "retrying"])("explains a saved action while handoff is %s even when Ymir is offline", async status => {
  const fetcher = show(status);
  expect(await screen.findByText("Temporarily offline")).toBeInTheDocument();
  expect(screen.getByText("Saved; notification processing is pending")).toBeInTheDocument();
  expect(screen.getByText(/You do not need to repeat the order action/)).toBeInTheDocument();
  if (status === "retrying") expect(screen.getByText(/retried automatically/)).toBeInTheDocument();
  expect(fetcher.mock.calls.every(([, options]) => !options?.method || options.method === "GET")).toBe(true);
});

it("does not claim delivery just because Ymir accepted a handoff", async () => {
  show("accepted");
  expect(await screen.findByText("Temporarily offline")).toBeInTheDocument();
  expect(screen.queryByText("Saved; notification processing is pending")).not.toBeInTheDocument();
  expect(screen.queryByText(/Notification delivered/)).not.toBeInTheDocument();
});
