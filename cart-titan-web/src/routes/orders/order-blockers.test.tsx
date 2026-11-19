import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, fireEvent, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { OrderBlockers, type BlockerSnapshot } from "./OrderBlockers";
import { getPrintBlockReason } from "../../shared/orders/packingSlips";
const source = { status: "available", source_status: "completed", source_modified_at: "2026-11-18T10:00:00Z", cart_total_amount: 100, cart_line_count: 1, source_line_count: 1, mismatch_reasons: [], lines: [], notes: [] };
const snapshot: BlockerSnapshot = { checked_at: "2026-11-19T10:00:00Z", operational_status: "needs_resolution", payment_state: "cleared", blockers: [{ code: "unexplained_hold", reason: "Operational hold — reason needs confirmation; no open case is linked.", owner: "Logistics lead / Customer Service", next_action: "Confirm the physical outcome.", section: "sec-audit", recorded_at: "2026-11-15T10:00:00Z" }], actions: { print: { allowed: false, reason: "Operational hold", permission: "print_batch.create" }, delivered: { allowed: false, reason: "Your role does not allow this action.", permission: "provider_status.update" } } };
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });
function show(data: BlockerSnapshot) {
  const fetcher = vi.fn(async (_url: string, _options?: RequestInit) => new Response(JSON.stringify(data), { status: 200 }));
  vi.stubGlobal("fetch", fetcher);
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><OrderBlockers orderId="demo" version={1} source={source} /></QueryClientProvider>);
  return fetcher;
}
it("explains an unknown hold separately from cleared payment and changed source, without writing", async () => {
  const fetcher = show(snapshot);
  await screen.findByText(snapshot.blockers[0].reason);
  expect(screen.getByText("Cleared")).toBeInTheDocument();
  expect(screen.getByText(/Source: Completed/)).toBeInTheDocument();
  expect(screen.getByText("View order history")).toHaveAttribute("href", "#sec-audit");
  fireEvent.click(screen.getByText("Action checks"));
  expect(screen.getByText("Your role does not allow this action.")).toBeVisible();
  expect(fetcher).toHaveBeenCalledTimes(1);
  expect(fetcher.mock.calls[0][1]?.method || "GET").toBe("GET");
});
it("shows no hold without implying every workflow action is ready", async () => {
  show({ ...snapshot, operational_status: "ready", blockers: [] });
  await screen.findByText(/No current hold was found/);
  expect(screen.getByText(/later workflow step or role restriction/)).toBeInTheDocument();
});
it("uses the server print decision rather than inventing an open case from status", () => {
  expect(getPrintBlockReason({ id: "demo", current_status: "needs_resolution", print_block_reason: "Confirm operational hold" })).toBe("Confirm operational hold");
  expect(getPrintBlockReason({ id: "demo", current_status: "ready", print_block_reason: null })).toBe("");
  expect(getPrintBlockReason({ id: "demo", current_status: "needs_resolution" })).not.toContain("open order case");
});
