import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, expect, it } from "vitest";
import type { ResolutionHistory } from "../../shared/api/types";
import { ResolutionHistoryPanel } from "./StockResolution";

afterEach(cleanup);

const originalCase: ResolutionHistory = {
  id: "case-1", type: "stock_exception", status: "closed", problem: "Original wash unavailable",
  reported_by: "warehouse@example.test", created_at: "2026-10-25T09:00:00Z",
  customer_confirmed: true, customer_decision: "resolve_items", contact_channel: "phone",
  decision_by: "cs@example.test", decision_at: "2026-10-25T09:15:00Z", refund_due: "10000",
  refund_confirmed_amount: "10000", resume_status: "ready_to_pack",
  approved_by: "finance@example.test", approved_at: "2026-10-25T09:20:00Z",
  outcome: "Customer decision applied; remaining products require picking",
  items: [{ sku: "WASH", name: "Original facial wash", quantity: 1, outcome: "swap", original_amount: "15000",
    replacement_sku: "NEW-WASH", replacement_name: "Replacement facial wash", replacement_amount: "5000" }],
  actions: [{ id: "safe-execution-id", type: "stock_resolution", status: "completed" }],
  events: [{ type: "customer_decision_recorded", note: "resolve_items: Customer agreed by phone", actor: "cs@example.test", at: "2026-10-25T09:30:00Z" }],
};

it("shows the saved before/after products, affected prices and confirmed difference", () => {
  render(<ResolutionHistoryPanel compact detail={{ resolution_history: [originalCase] }} />);
  expect(screen.getByText("Missing product replaced")).toBeVisible();
  expect(screen.getByText("Original facial wash")).toBeVisible();
  expect(screen.getByText("Replacement facial wash")).toBeVisible();
  expect(screen.getByText(/1 item · .*15,000/)).toBeVisible();
  expect(within(screen.getByText("Replacement facial wash").parentElement!).getByText(/1 item · .*5,000/)).toBeVisible();
  expect(screen.getByText(/10,000 refund confirmed/)).toBeVisible();
  expect(screen.getByText("Customer agreed by phone. Finance approved.")).toBeVisible();
  expect(screen.getByText("Returned to packing.")).toBeVisible();
  expect(screen.getByText("Resolved")).toBeVisible();
  expect(screen.queryByText(/safe-execution-id|resolve_items/)).not.toBeInTheDocument();
  const activity = screen.getByText("Activity").closest("details");
  expect(activity).not.toHaveAttribute("open");
  expect(within(activity!).getByText(/Customer decision recorded by cs/)).not.toBeVisible();
});

it("does not use another case's order-wide refund as this case's confirmation", () => {
  render(<ResolutionHistoryPanel detail={{ resolution_history: [{ ...originalCase, status: "awaiting_refund", refund_confirmed_amount: "0" }],
    refund_summary: { status: "partially_refunded", label: "Partially refunded", currency: "NGN", confirmed_amount: "10000", pending_amount: "10000", source_reported: false, requires_review: false } }} />);
  expect(screen.getByText(/10,000 refund awaiting confirmation/)).toBeVisible();
  expect(screen.queryByText(/refund confirmed/)).not.toBeInTheDocument();
  expect(screen.getByText("Waiting for refund confirmation.")).toBeVisible();
});

it("keeps multiple cases separate and does not hide their summaries", () => {
  render(<ResolutionHistoryPanel compact detail={{ resolution_history: [originalCase, {
    ...originalCase, id: "case-2", status: "awaiting_refund", refund_confirmed_amount: "0", customer_decision: "cancel_order",
  }] }} />);
  expect(screen.getByText("2 cases")).toBeVisible();
  expect(screen.getByText("Missing product replaced")).toBeVisible();
  expect(screen.getByText("Order cancellation")).toBeVisible();
  expect(screen.getByText(/10,000 refund confirmed/)).toBeVisible();
  expect(screen.getByText(/10,000 refund awaiting confirmation/)).toBeVisible();
});

it("does not invent a decision, replacement, price or refund before agreement", () => {
  render(<ResolutionHistoryPanel detail={{ resolution_history: [{ ...originalCase, status: "requested", customer_confirmed: false,
    customer_decision: null, refund_due: null, approved_by: null, outcome: null,
    items: [{ sku: "WASH", name: "Original facial wash", quantity: 1, outcome: "awaiting_customer" }],
  }] }} />);
  expect(screen.queryByText(/Customer agreed/)).not.toBeVisible();
  expect(screen.queryByText("Replaced with")).not.toBeInTheDocument();
  expect(screen.queryByText(/refund confirmed/)).not.toBeInTheDocument();
  expect(screen.getByText(/Price not recorded/)).toBeVisible();
  expect(screen.getByText("Waiting for Customer Service.")).toBeVisible();
});

it("describes additional payment and equal-price swaps separately from refunds", () => {
  const { rerender } = render(<ResolutionHistoryPanel detail={{ resolution_history: [{ ...originalCase, status: "awaiting_payment",
    refund_due: "0", additional_payment_due: "5000", items: [{ ...originalCase.items[0], replacement_amount: "20000" }],
  }] }} />);
  expect(screen.getByText(/5,000 additional payment due/)).toBeVisible();
  expect(screen.queryByText(/refund confirmed/)).not.toBeInTheDocument();
  rerender(<ResolutionHistoryPanel detail={{ resolution_history: [{ ...originalCase, refund_due: "0", additional_payment_due: "0",
    items: [{ ...originalCase.items[0], replacement_amount: "15000" }],
  }] }} />);
  expect(screen.getByText("No price difference.")).toBeVisible();
});

it("retains the local simulation explanation beside financial results", () => {
  render(<ResolutionHistoryPanel detail={{ resolution_history: [{ ...originalCase, local_test_adapter: true }] }} />);
  expect(screen.getByText("Local simulation — no real money moved.")).toBeVisible();
});

it.each([false, true])("omits history without a case, compact=%s", compact => {
  render(<ResolutionHistoryPanel compact={compact} detail={{ resolution_history: [] }} />);
  expect(screen.queryByRole("region", { name: "Resolution history" })).not.toBeInTheDocument();
});


it("preserves other resolution types without calling them missing-product cases", () => {
  render(<ResolutionHistoryPanel detail={{ resolution_history: [{ ...originalCase, type: "refund_review", status: "requested",
    customer_decision: null, customer_confirmed: false, refund_due: null, items: [],
  }] }} />);
  expect(screen.getByText("Refund Review")).toBeVisible();
  expect(screen.queryByText("Product unavailable")).not.toBeInTheDocument();
  expect(screen.getByText("Waiting for review.")).toBeVisible();
});
