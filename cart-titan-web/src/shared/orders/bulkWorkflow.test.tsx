import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { BulkWorkflow } from "./BulkWorkflowControls";
import { runWorkflowJobs, workflowActions, type WorkflowJob } from "./bulkWorkflow";
import type { OrderQueueItem } from "../api/types";

const row = (id: string, status = "ready_to_pack"): OrderQueueItem => ({
  id, external_order_ref: `ORDER-${id}`, customer_name: "Test", channel_code: "woo", route_code: "standard_delivery",
  current_status: status, payment_state: "cleared", item_count: 1, order_total_amount: "100", checkout_delivery_charge_amount: "0",
  latest_operational_event_at: "2026-10-12T00:00:00Z", latest_provider_code: null, latest_provider_reference: null,
  proof_status: "pending", is_actionable: true, bucket: status,
});
const response = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

it.each(workflowActions)("actually submits two orders for $key", async definition => {
  const rows = [row("1", definition.status), row("2", definition.status)];
  const fetchMock = vi.fn(async (url: string) => url.endsWith("/eligibility") ? response({ items: rows.map(r => ({
    id: r.id, external_order_ref: r.external_order_ref, version: r.latest_operational_event_at,
    actions: { [definition.key]: null }, providers: [{ code: "fez", name: "FEZ", mode: "manual" }], assignment_id: "assigned", provider_code: "fez",
  })) }) : response({ outcome: "updated", message: "Updated" }));
  vi.stubGlobal("fetch", fetchMock);
  const onResolved = vi.fn();
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <BulkWorkflow rows={rows} kind={definition.kind} disabled={false} revision={1} onResolved={onResolved} onBusy={() => {}} />
  </QueryClientProvider>);
  fireEvent.click(await screen.findByRole("button", { name: `${definition.label} (2)` }));
  if (definition.key === "assign") fireEvent.change(screen.getByLabelText("Delivery provider"), { target: { value: "fez" } });
  if (definition.key === "handover") fireEvent.change(screen.getByLabelText(/Receiving provider/), { target: { value: "FEZ Driver 001" } });
  if (definition.key === "rework") fireEvent.change(screen.getByLabelText("Reason for rework"), { target: { value: "Wrong contents" } });
  if (definition.key === "delivered") screen.getAllByLabelText(/Delivery confirmation/).forEach((input, i) => fireEvent.change(input, { target: { value: `Receipt ${i + 1}` } }));
  if (definition.key === "pickup_complete") {
    screen.getAllByLabelText("Collected by").forEach((input, i) => fireEvent.change(input, { target: { value: `Customer ${i + 1}` } }));
    screen.getAllByLabelText("Recipient accepted this order").forEach(input => fireEvent.click(input));
  }
  fireEvent.click(screen.getByRole("button", { name: "Apply to 2 eligible orders" }));
  await waitFor(() => expect(onResolved).toHaveBeenCalledWith(["1", "2"]));
  const mutations = fetchMock.mock.calls.filter(([url]) => url.includes("/actions/"));
  expect(mutations.map(([url]) => url)).toEqual([`/api/workflow/1/actions/${definition.key}`, `/api/workflow/2/actions/${definition.key}`]);
  expect(await screen.findByText("Finished: 2/2 orders")).toBeInTheDocument();
});

it("limits execution to four and retains partial per-order outcomes", async () => {
  let active = 0, peak = 0;
  vi.stubGlobal("fetch", vi.fn(async (url: string) => {
    active++; peak = Math.max(peak, active);
    await new Promise(resolve => setTimeout(resolve, 5)); active--;
    return url.includes("/3/") ? response({ detail: "Payment held" }, 409) : response({ outcome: "updated", message: "Updated" });
  }));
  const jobs: WorkflowJob[] = Array.from({ length: 12 }, (_, i) => ({ id: String(i), reference: `ORDER-${i}`, action: "picked", input: { request_id: crypto.randomUUID(), expected_version: "2026-10-12T00:00:00Z", note: "" } }));
  const results = await runWorkflowJobs(jobs, () => {});
  expect(peak).toBe(4);
  expect(results.filter(r => r.outcome === "updated")).toHaveLength(11);
  expect(results.find(r => r.id === "3")).toMatchObject({ outcome: "skipped", message: "Payment held" });
});

it("reconciles a lost response using the exact request receipt", async () => {
  const fetchMock = vi.fn(async (url: string) => {
    if (url.includes("/actions/")) throw new TypeError("Connection lost");
    return response({ outcome: "updated" });
  });
  vi.stubGlobal("fetch", fetchMock);
  const results = await runWorkflowJobs([{ id: "1", reference: "ORDER-1", action: "picked", input: { request_id: "request-1", expected_version: "2026-10-12T00:00:00Z", note: "" } }], () => {});
  expect(results[0].outcome).toBe("updated");
  expect(fetchMock.mock.calls.map(([url]) => url)).toEqual(["/api/workflow/1/actions/picked", "/api/workflow/1/requests/request-1"]);
});

it("explicitly applies to the eligible subset and shows the blocked reason", async () => {
  const rows = [row("1", "picked"), row("2", "picked")];
  const fetchMock = vi.fn(async (url: string) => url.endsWith("/eligibility") ? response({ items: rows.map(r => ({ id: r.id, external_order_ref: r.external_order_ref, version: r.latest_operational_event_at, actions: { ready: r.id === "1" ? null : "You picked this order" }, providers: [] })) }) : response({ outcome: "updated", message: "Updated" }));
  vi.stubGlobal("fetch", fetchMock);
  const onResolved = vi.fn();
  render(<QueryClientProvider client={new QueryClient()}><BulkWorkflow rows={rows} kind="orders" disabled={false} revision={1} onResolved={onResolved} onBusy={() => {}} /></QueryClientProvider>);
  fireEvent.click(await screen.findByRole("button", { name: "QC passed (1)" }));
  expect(screen.getByText(/1 eligible · 1 blocked/)).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Apply to 1 eligible orders" }));
  await waitFor(() => expect(onResolved).toHaveBeenCalledWith(["1"]));
  expect(fetchMock.mock.calls.filter(([url]) => url.includes("/actions/"))).toHaveLength(1);
});


it("shows all approved providers by default and makes service/area matching optional", async () => {
  const rows = [row("1", "ready"), row("2", "ready")];
  const fetchMock = vi.fn(async (url: string) => url.endsWith("/eligibility") ? response({ items: rows.map(r => ({
    id: r.id, external_order_ref: r.external_order_ref, version: r.latest_operational_event_at,
    actions: { assign: null }, providers: [
      { code: "fez", name: "FEZ", mode: "manual", matches_order: true },
      { code: "kiakia", name: "KiaKia", mode: "manual", matches_order: false },
    ], assignment_id: null, provider_code: null,
  })) }) : response({ outcome: "updated", message: "Updated" }));
  vi.stubGlobal("fetch", fetchMock);
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <BulkWorkflow rows={rows} kind="logistics" disabled={false} revision={1} onResolved={() => {}} onBusy={() => {}} />
  </QueryClientProvider>);
  fireEvent.click(await screen.findByRole("button", { name: "Assign provider (2)" }));
  const filter = screen.getByLabelText("Matching providers only");
  expect(filter).not.toBeChecked();
  expect(screen.getByRole("option", { name: "KiaKia" })).toBeInTheDocument();
  fireEvent.change(screen.getByLabelText("Delivery provider"), { target: { value: "kiakia" } });
  fireEvent.click(filter);
  expect(screen.queryByRole("option", { name: "KiaKia" })).not.toBeInTheDocument();
  expect(screen.getByLabelText("Delivery provider")).toHaveValue("");
  fireEvent.click(filter);
  fireEvent.change(screen.getByLabelText("Delivery provider"), { target: { value: "kiakia" } });
  fireEvent.click(screen.getByRole("button", { name: "Apply to 2 eligible orders" }));
  await waitFor(() => expect(fetchMock.mock.calls.filter(([url]) => url.includes("/actions/"))).toHaveLength(2));
  for (const call of fetchMock.mock.calls.filter(([url]) => url.includes("/actions/"))) {
    const options = (call as unknown as [string, RequestInit])[1];
    expect(JSON.parse(String(options.body))).toMatchObject({ provider_code: "kiakia" });
  }
});

it("requires optional matches across every selected order and explains an empty matching list", async () => {
  const rows = [row("1", "ready"), row("2", "ready")];
  vi.stubGlobal("fetch", vi.fn(async () => response({ items: rows.map(r => ({
    id: r.id, external_order_ref: r.external_order_ref, version: r.latest_operational_event_at,
    actions: { assign: null }, providers: [{ code: "fez", name: "FEZ", mode: "manual", matches_order: r.id === "1" }],
  })) })));
  render(<QueryClientProvider client={new QueryClient()}>
    <BulkWorkflow rows={rows} kind="logistics" disabled={false} revision={1} onResolved={() => {}} onBusy={() => {}} />
  </QueryClientProvider>);
  fireEvent.click(await screen.findByRole("button", { name: "Assign provider (2)" }));
  expect(screen.getByRole("option", { name: "FEZ" })).toBeInTheDocument();
  fireEvent.click(screen.getByLabelText("Matching providers only"));
  expect(screen.queryByRole("option", { name: "FEZ" })).not.toBeInTheDocument();
  expect(screen.getByText(/Turn off Matching providers only/)).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Apply to 2 eligible orders" })).toBeDisabled();
});
