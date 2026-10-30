import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";
import { OrderDetailPanel } from "./OrderDetailPanel";
import { CustomerCommsPage } from "../customer-comms/CustomerCommsPage";

vi.mock("../../shared/auth/AuthContext", () => ({ useAuth: () => ({ user: { permissions: [] } }) }));
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

const detail = { id: "order-1", external_order_ref: "TEST-123", storefront_code: "woocommerce", channel_code: "ECOM", route_code: "pickup", fulfillment_method_code: "store_pickup", current_status: "ready", payment_state: "cleared", currency_code: "NGN", order_total_amount: "1000", customer_name_snapshot: "Ada Test", lines: [], assignments: [], resolutions: [], payment_snapshots: [], print_batch_ids: [], reconciliation_block_reasons: [], notification_handoffs: [] };

function mount(view: "detail" | "messages", delivery: string | null, label: string | null, paused = false) {
  const comms = { status: "available", source_ref: "woo_order:TEST-123", customer_email: "buyer@example.test", summary: { total_notifications: 1, sent: 1, delivered: delivery === "delivered" ? 1 : 0, delayed: delivery === "delayed" ? 1 : 0, bounced: delivery === "bounced" ? 1 : 0, pending: 0, processing: 0, failed: 0, suppressed: 0, retryable: 0, sending_paused: paused }, items: [{ notification_id: "notification-1", event_type: "pickup_ready", event_label: "Pickup ready", status: "sent", subject: "Your order is ready", recipient_email: "buyer@example.test", attempt_count: 1, max_attempts: 3, created_at: "2026-10-29T20:00:00Z", last_attempted_at: "2026-10-29T20:00:00Z", next_attempt_at: "2026-10-29T20:01:00Z", can_retry: false, delivery_status: delivery, delivery_status_label: label, delivery_reason: delivery === "delayed" ? "Mailbox full" : delivery === "bounced" ? "Unknown recipient" : null, delivery_at: "2026-10-29T20:02:00Z" }] };
  const fetcher = vi.fn(async (input: RequestInfo | URL) => {
    const path = new URL(String(input), "http://localhost").pathname;
    const body = path.endsWith("/order-1") ? detail : path.endsWith("/timeline") ? [] : path.endsWith("/customer-comms") ? comms : { available: false };
    return new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } });
  });
  vi.stubGlobal("fetch", fetcher);
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><MemoryRouter initialEntries={["/customer-comms?order=order-1"]}>{view === "detail" ? <OrderDetailPanel orderId="order-1" routeKind="orders" onClose={() => {}} /> : <CustomerCommsPage />}</MemoryRouter></QueryClientProvider>);
  return fetcher;
}

it.each(["detail", "messages"] as const)("%s keeps legacy provider acceptance distinct from delivery", async view => {
  mount(view, null, null);
  expect((await screen.findAllByText("Accepted by mail provider")).length).toBeGreaterThan(0);
  const metric = screen.getByText("Delivered").closest(view === "detail" ? ".ct-comms-stat" : "article");
  expect(metric).not.toBeNull();
  expect(within(metric as HTMLElement).getByText("0")).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /Retry email|^Retry$/ })).not.toBeInTheDocument();
});

it.each(["detail", "messages"] as const)("%s shows delayed status, reason, and no resend for an accepted message", async view => {
  mount(view, "delayed", "Delivery delayed");
  expect((await screen.findAllByText("Delivery delayed")).length).toBeGreaterThan(0);
  expect(screen.getByText(/Mailbox full/)).toBeInTheDocument();
  expect(screen.queryByText("Next automatic retry")).not.toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /Retry email|^Retry$/ })).not.toBeInTheDocument();
});

it.each(["detail", "messages"] as const)("%s shows verified delivery independently of queue status", async view => {
  mount(view, "delivered", "Delivered to recipient server");
  expect((await screen.findAllByText("Delivered to recipient server")).length).toBeGreaterThan(0);
  const metric = screen.getByText("Delivered").closest(view === "detail" ? ".ct-comms-stat" : "article");
  expect(within(metric as HTMLElement).getByText("1")).toBeInTheDocument();
});

it.each(["detail", "messages"] as const)("%s surfaces a bounce and the operational sending pause", async view => {
  mount(view, "bounced", "Delivery bounced", true);
  expect((await screen.findAllByText("Delivery bounced")).length).toBeGreaterThan(0);
  expect(screen.getByText(/Unknown recipient/)).toBeInTheDocument();
  expect(screen.getByText("Automated customer sending is paused")).toBeInTheDocument();
});
