import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";
import type { CustomerComms, OrderDetail } from "../../shared/api/types";
import { OrderDetailPanel } from "./OrderDetailPanel";

const auth = vi.hoisted(() => ({ permissions: ["queue.read", "order.read", "provider.assign", "print_batch.create", "payment_verification.review", "refund.approve"], role_codes: ["head_ops"] }));
vi.mock("../../shared/auth/AuthContext", () => ({ useAuth: () => ({ user: auth }) }));
const detail: OrderDetail = {
  id: "order-compact", external_order_ref: "DEMO-COMPACT", storefront_code: "buybetter", channel_code: "woo", route_code: "lagos", route_name: "Lagos",
  fulfillment_method_code: "delivery", service_level_code: "same_day", delivery_area_code: "ikoyi", delivery_area_label: "Ikoyi", coverage_code: "lagos_island", state_code: "LA",
  destination_label: "Ikoyi", delivery_address_label: "12 Example Street, Ikoyi", current_status: "ready", payment_state: "cleared", customer_name_snapshot: "Demo customer",
  currency_code: "NGN", order_total_amount: "1500.25", checkout_delivery_charge_amount: "200", reconciliation_block_reasons: [], approved_zero_value_exception: false,
  is_actionable: true, lines: [{ id: "line-1", sku: "SKU-DEMO", product_name_snapshot: "Demo serum", quantity_ordered: 1, line_total_amount: "1300.25" }],
  assignments: [{ id: "assignment-1", provider_code: "fez", provider_name: "FEZ", provider_mode: "manual", assignment_status: "assigned", assigned_at: "2026-11-10T00:00:00Z" }],
  resolutions: [], payment_snapshots: [{ id: "payment-1", payment_provider_code: "paystack", provider_transaction_ref: "DEMO-PAYMENT", amount_captured: "1500.25", currency_code: "NGN", payment_status: "success", verification_status: "verified" }], print_batch_ids: ["print-1"],
};
const comms: CustomerComms = {
  status: "available", summary: { total_notifications: 1, sent: 1, delivered: 1, pending: 0, processing: 0, failed: 0, suppressed: 0, retryable: 0 },
  items: [{ notification_id: "email-1", event_type: "order_ready", event_label: "Order ready", status: "sent", delivery_status: "delivered", attempt_count: 1, max_attempts: 3, created_at: "2026-11-10T00:00:00Z", can_retry: false }],
};
const response = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });
function show(overrides: Partial<OrderDetail> = {}, options: { hash?: string; routeKind?: "orders" | "logistics" | "finance"; variant?: "page" | "drawer"; comms?: CustomerComms; historyError?: boolean; delayedDetail?: Promise<void> } = {}) {
  const snapshot = { ...detail, ...overrides };
  const fetcher = vi.fn(async (url: string, _options?: RequestInit) => {
    if (url.endsWith("/order-compact")) { await options.delayedDetail; return response(snapshot); }
    if (url.endsWith("/timeline")) return options.historyError ? response({ detail: "History offline" }, 503) : response([{ event_type: "qc_passed", occurred_at: "2026-11-10T00:00:00Z", performed_by_ref: "Demo QC" }]);
    if (url.endsWith("/customer-comms")) return response(options.comms || comms);
    if (url.endsWith("/source-truth")) return response({ status: "available", mismatch_reasons: [], cart_total_amount: snapshot.order_total_amount, source_total_amount: snapshot.order_total_amount, cart_line_count: snapshot.lines.length, source_line_count: snapshot.lines.length, lines: [], notes: [] });
    return response({ items: [] });
  });
  vi.stubGlobal("fetch", fetcher);
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const result = render(<QueryClientProvider client={client}><MemoryRouter initialEntries={[`/orders/order-compact${options.hash || ""}`]}><OrderDetailPanel orderId="order-compact" routeKind={options.routeKind || "orders"} variant={options.variant || "page"} onClose={() => {}} /></MemoryRouter></QueryClientProvider>);
  return { ...result, fetcher, client };
}
const section = (container: HTMLElement, id: string) => container.querySelector<HTMLElement>(`#sec-${id}`)!;
afterEach(() => { cleanup(); vi.unstubAllGlobals(); auth.permissions = ["queue.read", "order.read", "provider.assign", "print_batch.create", "payment_verification.review", "refund.approve"]; });

it.each(["orders", "logistics", "finance"] as const)("keeps the %s caller and its anchors while collapsing ordinary secondary evidence", async routeKind => {
  const { container, fetcher } = show({}, { routeKind });
  await screen.findByText("Demo serum");
  await waitFor(() => expect(section(container, "comms")).not.toHaveAttribute("open"));
  expect(container.querySelector(".ct-order-detail-page")).toHaveAttribute("data-route-detail", routeKind);
  expect(screen.getByRole("navigation", { name: "Order detail sections" }).querySelectorAll("a")).toHaveLength(10);
  for (const id of ["payment", "comms", "feedback", "finance", "slip", "fulfillment", "audit"]) expect(section(container, id)).not.toHaveAttribute("open");
  expect(within(section(container, "payment")).getByText(/Settlement not recorded/)).toBeInTheDocument();
  expect(screen.queryByText("No variant captured")).not.toBeInTheDocument();
  expect(screen.getAllByText("N1,500.25").length).toBeGreaterThan(0);
  expect(fetcher.mock.calls.every(([url, options]) => !options?.method || options.method === "GET" || url.endsWith("/workflow/eligibility"))).toBe(true);
});

it("opens existing content through section links and preserves waybill form values when collapsed", async () => {
  const { container, fetcher } = show();
  await screen.findByText("Demo serum");
  fireEvent.click(within(screen.getByRole("navigation", { name: "Order detail sections" })).getByRole("link", { name: "Fulfillment" }));
  const fulfillment = section(container, "fulfillment");
  expect(fulfillment).toHaveAttribute("open");
  fireEvent.click(within(fulfillment).getByRole("button", { name: "Add waybill" }));
  fireEvent.change(within(fulfillment).getByLabelText("Waybill number"), { target: { value: "UNSAVED-WAYBILL" } });
  fireEvent.click(fulfillment.querySelector("summary")!);
  expect(fulfillment).not.toHaveAttribute("open");
  fireEvent.click(fulfillment.querySelector("summary")!);
  expect(within(fulfillment).getByLabelText("Waybill number")).toHaveValue("UNSAVED-WAYBILL");
  expect(fetcher.mock.calls.some(([url]) => url.endsWith("/waybill"))).toBe(false);
});

it("reveals a direct hash only after delayed order loading", async () => {
  let release: () => void = () => {};
  const delayedDetail = new Promise<void>(resolve => { release = resolve; });
  const { container, fetcher } = show({}, { hash: "#sec-feedback", delayedDetail });
  expect(screen.getByText("Loading order detail")).toBeInTheDocument();
  release();
  await screen.findByText("Demo serum");
  await waitFor(() => expect(section(container, "feedback")).toHaveAttribute("open"));
  expect(fetcher.mock.calls.some(([url]) => url.endsWith("/feedback-requests"))).toBe(false);
});

it("keeps missing payment, refund review, failed notifications and failed fulfillment visible", async () => {
  const { container } = show({
    payment_snapshots: [], payment_state: "held", current_status: "finance_review", reconciliation_block_reasons: ["source_total_mismatch"],
    refund_summary: { status: "pending", label: "Refund pending", currency: "NGN", confirmed_amount: "0", pending_amount: "200", source_reported: false, requires_review: true },
    provider_order_submissions: [{ provider_code: "fez", submission_status: "unknown", failure_reason: "Original booking needs checking" }],
  }, { comms: { ...comms, summary: { ...comms.summary, failed: 1, retryable: 1 } }, historyError: true });
  await screen.findByText("Demo serum");
  for (const id of ["payment", "comms", "finance", "fulfillment", "audit"]) await waitFor(() => expect(section(container, id)).toHaveAttribute("open"));
  expect(screen.getByText("Cart total differs from Woo.")).toBeInTheDocument();
  expect(screen.getByText("History offline")).toBeInTheDocument();
  expect(within(section(container, "audit")).queryByText("No audit history yet.")).not.toBeInTheDocument();
  expect(within(section(container, "payment")).getByText("No payment evidence captured yet")).toBeInTheDocument();
});

it("does not turn an absent amount/status into the order total or verified payment, and preserves explicit zero", async () => {
  const unknown = { ...detail.payment_snapshots[0], amount_captured: null, verification_status: "", settlement_status: null };
  const first = show({ payment_snapshots: [unknown] });
  await screen.findByText("Demo serum");
  const payment = section(first.container, "payment");
  expect(payment).toHaveAttribute("open");
  expect(within(payment).getByText("Amount not recorded", { selector: "strong" })).toBeInTheDocument();
  expect(within(payment).queryByText("Verified", { selector: ".ct-card-state-pill" })).not.toBeInTheDocument();
  first.unmount();
  const second = show({ payment_snapshots: [{ ...unknown, amount_captured: "0" }] });
  await screen.findByText("Demo serum");
  expect(within(section(second.container, "payment")).getByText("N0", { selector: ".ct-evidence-amount strong" })).toBeInTheDocument();
});

it("preserves the drawer layout and Finance role restrictions", async () => {
  auth.permissions = ["queue.read", "order.read"];
  const { container } = show({}, { variant: "drawer" });
  await screen.findByText("Demo serum");
  expect(container.querySelector(".ct-order-drawer")).toBeInTheDocument();
  expect(screen.queryByRole("navigation", { name: "Order detail sections" })).not.toBeInTheDocument();
  expect(container.querySelector(".ct-detail-disclosure")).not.toBeInTheDocument();
  expect(screen.queryByRole("heading", { name: "Finance review" })).not.toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Add waybill" })).not.toBeInTheDocument();
});

it("keeps required free-merchandise approval outside collapsed secondary sections", async () => {
  auth.permissions.push("zero_value_exception.approve");
  const { container, fetcher } = show({
    current_status: "needs_reconciliation", order_total_amount: "3000", source_charge_breakdown: { shipping: "3000", fees: "0", tax: "0" },
    lines: [{ ...detail.lines[0], line_total_amount: "0" }], reconciliation_block_reasons: ["missing_positive_line_total"],
    payment_snapshots: [{ ...detail.payment_snapshots[0], amount_captured: "3000" }],
  });
  const approval = await screen.findByRole("region", { name: "Free merchandise review" });
  expect(approval.closest("details")).toBeNull();
  expect(within(approval).getByRole("button", { name: "Approve free merchandise" })).toBeInTheDocument();
  expect(section(container, "workflow")).toContainElement(approval);
  expect(fetcher.mock.calls.some(([url]) => url.endsWith("/zero-value-exception/approve"))).toBe(false);
});

it("keeps an incomplete verified-payment record open without inventing its amount", async () => {
  const { container } = show({ payment_snapshots: [{ ...detail.payment_snapshots[0], amount_captured: null }] });
  await screen.findByText("Demo serum");
  expect(section(container, "payment")).toHaveAttribute("open");
  expect(within(section(container, "payment")).getByText("Amount not recorded", { selector: "strong" })).toBeInTheDocument();
});

it.each(["refund", "additional payment"])("keeps a pending %s visible even after review is complete", async kind => {
  const { container } = show({ refund_summary: {
    status: "pending", label: "Correction", currency: "NGN", confirmed_amount: "0", pending_amount: kind === "refund" ? "200" : "0", source_reported: false, requires_review: false,
    ...(kind === "additional payment" ? { additional_payment: { status: "pending", label: "Additional payment pending", confirmed_amount: "0", pending_amount: "200", currency: "NGN", confirmation_sources: [] } } : {}),
  } });
  await screen.findByText("Demo serum");
  expect(section(container, "payment")).toHaveAttribute("open");
  expect(section(container, "finance")).toHaveAttribute("open");
});


it("keeps one optional delivery form and its typed values across detail refreshes", async () => {
  auth.permissions.push("proof.capture");
  const { container, client } = show();
  await screen.findByText("Demo serum");
  fireEvent.click(screen.getByRole("link", { name: "Fulfillment" }));
  fireEvent.click(await screen.findByRole("button", { name: "Add delivery details (optional)" }));
  fireEvent.change(screen.getByLabelText("Rider name (optional)"), { target: { value: "Example rider" } });
  for (let index = 0; index < 3; index += 1) await client.invalidateQueries({ queryKey: ["orders", "order-compact"] });
  expect(container.querySelectorAll(".ct-optional-delivery-details")).toHaveLength(1);
  expect(screen.getAllByLabelText("Rider name (optional)")).toHaveLength(1);
  expect(screen.getByLabelText("Rider name (optional)")).toHaveValue("Example rider");
});
