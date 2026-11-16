import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { BulkWorkflow } from "./BulkWorkflowControls";
import type { Eligibility } from "./bulkWorkflow";
import type { OrderQueueItem } from "../api/types";

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

it.each(["", "Receiving desk 123"])("hands over mixed assigned providers with optional reference %j and excludes held orders", async reference => {
  const rows: OrderQueueItem[] = ["1", "2", "3"].map(id => ({
    id, external_order_ref: `ORDER-${id}`, customer_name: "Example", channel_code: "woo", route_code: "standard_delivery",
    current_status: "ready", payment_state: "cleared", item_count: 1, order_total_amount: "100", checkout_delivery_charge_amount: "0",
    latest_operational_event_at: "2026-11-16T00:00:00Z", latest_provider_code: id === "1" ? "fez_interstate" : "dle_interstate",
    latest_provider_reference: null, proof_status: "pending", is_actionable: id !== "3", bucket: "ready",
  }));
  const providers = [{ code: "fez_interstate", name: "Fez Interstate", mode: "manual" }, { code: "dle_interstate", name: "DLE Interstate", mode: "manual" }];
  const items: Eligibility[] = rows.map(row => ({
    id: row.id, external_order_ref: row.external_order_ref, version: row.latest_operational_event_at,
    actions: { handover: row.id === "3" ? "Payment on hold" : null }, providers,
    assignment_id: `assignment-${row.id}`, provider_code: row.latest_provider_code || null,
  }));
  const fetcher = vi.fn(async (url: string, _init?: RequestInit) => new Response(JSON.stringify(url.endsWith("/eligibility") ? { items } : { outcome: "updated", message: "Updated" }), { status: 200 }));
  vi.stubGlobal("fetch", fetcher);
  const onResolved = vi.fn();
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <BulkWorkflow rows={rows} kind="logistics" disabled={false} revision={1} onResolved={onResolved} onBusy={() => {}} />
  </QueryClientProvider>);
  fireEvent.click(await screen.findByRole("button", { name: "Record provider handover (2)" }));
  const input = screen.getByLabelText("Receiving provider / handover reference (optional)");
  expect(input).not.toBeRequired();
  expect(screen.getByText(/Add waybill numbers later/)).toBeInTheDocument();
  fireEvent.click(screen.getByText("Review 2 included orders"));
  expect(screen.getByText("Fez Interstate")).toBeVisible();
  expect(screen.getByText("DLE Interstate")).toBeVisible();
  if (reference) fireEvent.change(input, { target: { value: reference } });
  fireEvent.click(screen.getByRole("button", { name: "Apply to 2 eligible orders" }));
  await waitFor(() => expect(onResolved).toHaveBeenCalledWith(["1", "2"]));
  const mutations = fetcher.mock.calls.filter(([url]) => url.includes("/actions/"));
  expect(mutations.map(([url]) => url)).toEqual(["/api/workflow/1/actions/handover", "/api/workflow/2/actions/handover"]);
  for (const call of mutations) {
    const payload = JSON.parse(String(call[1]?.body));
    expect(payload.handover_reference).toBe(reference);
    expect(payload).not.toHaveProperty("provider_code");
    expect(payload).not.toHaveProperty("provider_reference");
    expect(payload.expected_version).toBe("2026-11-16T00:00:00Z");
  }
  expect(screen.getByText("1 excluded orders were left unchanged.")).toBeInTheDocument();
});
