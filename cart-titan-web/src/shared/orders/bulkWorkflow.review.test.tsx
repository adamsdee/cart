import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { BulkWorkflow } from "./BulkWorkflowControls";
import type { Eligibility } from "./bulkWorkflow";
import type { OrderQueueItem } from "../api/types";

const rows: OrderQueueItem[] = ["1", "2", "3"].map(id => ({
  id, external_order_ref: `ORDER-${id}`, customer_name: `Customer ${id}`, channel_code: "woo", route_code: "standard_delivery",
  current_status: "ready", payment_state: "cleared", item_count: 1, order_total_amount: "100", checkout_delivery_charge_amount: "0",
  latest_operational_event_at: "2026-11-10T00:00:00Z", latest_provider_code: null, latest_provider_reference: null,
  proof_status: "pending", is_actionable: true, bucket: "ready",
}));
const eligibility = (id: string, reason: string | null = null): Eligibility => ({
  id, external_order_ref: `ORDER-${id}`, version: "version-original", actions: { assign: reason, handover: "Provider not assigned" },
  providers: [{ code: "fez", name: "FEZ", mode: "manual", matches_order: true }, { code: "other", name: "Other approved", mode: "manual", matches_order: false }], assignment_id: null, provider_code: null,
});
const response = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });
function mount(fetchMock: unknown, selected = rows) {
  vi.stubGlobal("fetch", fetchMock);
  const onResolved = vi.fn(), onBusy = vi.fn(), onClear = vi.fn();
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const view = (items: OrderQueueItem[], revision = 1, disabled = false) => <QueryClientProvider client={client}><BulkWorkflow rows={items} kind="logistics" disabled={disabled} revision={revision} onResolved={onResolved} onBusy={onBusy} onClear={onClear} /></QueryClientProvider>;
  const result = render(view(selected));
  return { ...result, view, onResolved, onBusy, onClear, client };
}
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

it("reviews only the chosen action's grouped blockers and keeps provider, estimates and note", async () => {
  const fetchMock = vi.fn(async () => response({ items: [eligibility("1"), eligibility("2", "Delivery address missing"), eligibility("3", "Delivery address missing")] }));
  mount(fetchMock);
  fireEvent.click(await screen.findByRole("button", { name: "Assign provider (1)" }));
  const review = screen.getByRole("dialog", { name: "Assign delivery provider" });
  fireEvent.change(within(review).getByLabelText("Delivery provider"), { target: { value: "fez" } });
  fireEvent.click(within(review).getByText("Review 1 orders & cost estimates"));
  fireEvent.change(within(review).getByLabelText("Estimated delivery cost (optional)"), { target: { value: "1299.75" } });
  fireEvent.click(within(review).getByText("Add a note"));
  fireEvent.change(within(review).getByLabelText("Note (optional)"), { target: { value: "Keep this context" } });
  fireEvent.click(within(review).getByRole("button", { name: "View 2" }));
  const blockers = screen.getByRole("dialog", { name: "2 orders need attention" });
  expect(within(blockers).getAllByRole("heading", { name: /Delivery address missing/ })).toHaveLength(1);
  expect(within(blockers).queryByText("Provider not assigned")).not.toBeInTheDocument();
  fireEvent.change(within(blockers).getByLabelText("Search blocked orders"), { target: { value: "ORDER-3" } });
  expect(within(blockers).queryByText("ORDER-2")).not.toBeInTheDocument();
  expect(within(blockers).getByText("ORDER-3")).toBeInTheDocument();
  fireEvent.click(within(blockers).getByRole("button", { name: "Back to review" }));
  expect(within(review).getByLabelText("Delivery provider")).toHaveValue("fez");
  expect(within(review).getByLabelText("Estimated delivery cost (optional)")).toHaveValue(1299.75);
  expect(within(review).getByLabelText("Note (optional)")).toHaveValue("Keep this context");
  fireEvent.click(within(review).getByRole("button", { name: "View 2" }));
  const search = within(screen.getByRole("dialog", { name: "2 orders need attention" })).getByLabelText("Search blocked orders");
  fireEvent.change(search, { target: { value: "ORDER-2" } });
  fireEvent.keyDown(search, { key: "Escape" });
  expect(screen.queryByRole("dialog", { name: "2 orders need attention" })).not.toBeInTheDocument();
  expect(within(review).getByLabelText("Note (optional)")).toHaveValue("Keep this context");
});

it("does not submit incomplete or duplicate eligibility and can clear an all-blocked selection", async () => {
  let items = [eligibility("1")];
  const fetchMock = vi.fn(async () => response({ items }));
  const app = mount(fetchMock);
  await screen.findByText(/Eligibility could not be checked/);
  expect(screen.getByRole("button", { name: "Assign provider (1)" })).toBeDisabled();
  items = [eligibility("1"), eligibility("1"), eligibility("3")];
  fireEvent.click(screen.getByRole("button", { name: "Retry check" }));
  await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(2));
  expect(screen.getByRole("button", { name: /Assign provider/ })).toBeDisabled();
  items = rows.map(row => eligibility(row.id, "Stock verification needed"));
  fireEvent.click(screen.getByRole("button", { name: "Retry check" }));
  await screen.findByText("0 can proceed");
  expect(screen.getByRole("button", { name: "Assign provider (0)" })).toBeDisabled();
  fireEvent.click(screen.getByRole("button", { name: "3 need attention" }));
  expect(screen.getByRole("dialog", { name: "3 orders need attention" })).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Back to selection" }));
  fireEvent.click(screen.getByRole("button", { name: "Clear" }));
  expect(app.onClear).toHaveBeenCalledOnce();
});

it("resets the form on selection changes and prevents stale and failed checks from submitting", async () => {
  let fail = false;
  const fetchMock = vi.fn(async (_url: string) => fail ? response({ detail: "Temporarily unavailable" }, 503) : response({ items: rows.map(row => eligibility(row.id)) }));
  const app = mount(fetchMock);
  fireEvent.click(await screen.findByRole("button", { name: "Assign provider (3)" }));
  fireEvent.change(screen.getByLabelText("Delivery provider"), { target: { value: "fez" } });
  app.rerender(app.view(rows, 1, true));
  expect(screen.getByRole("button", { name: "Apply to 3 eligible orders" })).toBeDisabled();
  fail = true;
  app.rerender(app.view(rows, 2));
  await screen.findByText(/Eligibility is unavailable/);
  expect(screen.getByRole("button", { name: "Apply to 0 eligible orders" })).toBeDisabled();
  app.rerender(app.view(rows.slice(0, 1), 3));
  await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  expect(fetchMock.mock.calls.every(call => !String(call[0]).includes("/actions/"))).toBe(true);
});

it("clears an invisible provider after search and submits exact kobo with blank estimates omitted", async () => {
  const fetchMock = vi.fn(async (url: string, _options?: RequestInit) => url.endsWith("/eligibility") ? response({ items: rows.map(row => eligibility(row.id)) }) : response({ outcome: "updated", message: "Saved" }));
  const app = mount(fetchMock);
  fireEvent.click(await screen.findByRole("button", { name: "Assign provider (3)" }));
  fireEvent.change(screen.getByLabelText("Delivery provider"), { target: { value: "fez" } });
  fireEvent.change(screen.getByLabelText("Search providers"), { target: { value: "Other" } });
  expect(screen.getByLabelText("Delivery provider")).toHaveValue("");
  expect(screen.getByRole("button", { name: "Apply to 3 eligible orders" })).toBeDisabled();
  fireEvent.change(screen.getByLabelText("Search providers"), { target: { value: "" } });
  fireEvent.change(screen.getByLabelText("Delivery provider"), { target: { value: "other" } });
  fireEvent.click(screen.getByText("Review 3 orders & cost estimates"));
  fireEvent.change(screen.getAllByLabelText("Estimated delivery cost (optional)")[1], { target: { value: "123.45" } });
  fireEvent.click(screen.getByRole("button", { name: "Apply to 3 eligible orders" }));
  await waitFor(() => expect(app.onResolved).toHaveBeenCalledWith(["1", "2", "3"]));
  const calls = fetchMock.mock.calls.filter(([url]) => url.includes("/actions/"));
  const bodies = calls.map(([, options]) => JSON.parse(String(options?.body)));
  expect(bodies[1]).toMatchObject({ estimated_delivery_cost_amount: "123.45", provider_code: "other", expected_version: "version-original" });
  expect(bodies[0]).not.toHaveProperty("estimated_delivery_cost_amount");
  expect(bodies[2]).not.toHaveProperty("estimated_delivery_cost_amount");
});

it("distinguishes every outcome and retries only failed/unknown attempts with their original identities", async () => {
  const selected = ["1", "2", "3", "4", "5", "6"].map(id => ({ ...rows[0], id, external_order_ref: `ORDER-${id}` }));
  const seen = new Map<string, string[]>();
  const fetchMock = vi.fn(async (url: string, options?: RequestInit) => {
    if (url.endsWith("/eligibility")) return response({ items: selected.map(row => eligibility(row.id, row.id === "6" ? "Excluded order" : null)) });
    if (url.includes("/requests/")) return response({ detail: "Unconfirmed" }, 404);
    const id = url.split("/")[3];
    const requests = seen.get(id) || []; requests.push(String(options?.body)); seen.set(id, requests);
    if (requests.length > 1) return response({ outcome: "updated", message: "Confirmed original request" });
    if (id === "2") return response({ outcome: "no_change", message: "Already assigned" });
    if (id === "3") return response({ detail: "Order changed" }, 409);
    if (id === "4") return response({ detail: "Permission changed" }, 403);
    if (id === "5") throw new TypeError("Lost response");
    return response({ outcome: "updated", message: "Assigned" });
  });
  const app = mount(fetchMock, selected);
  fireEvent.click(await screen.findByRole("button", { name: "Assign provider (5)" }));
  fireEvent.change(screen.getByLabelText("Delivery provider"), { target: { value: "fez" } });
  fireEvent.click(screen.getByRole("button", { name: "Apply to 5 eligible orders" }));
  await screen.findByText("Finished: 5/5 orders");
  expect(app.onResolved).toHaveBeenCalledWith(["1", "2"]);
  expect(screen.getByText(/ORDER-3 · Skipped/)).toBeInTheDocument();
  expect(screen.getByText(/ORDER-4 · Failed/)).toBeInTheDocument();
  expect(screen.getByText(/ORDER-5 · Result not confirmed/)).toBeInTheDocument();
  expect(screen.getByText("1 excluded orders were left unchanged.")).toBeInTheDocument();
  fireEvent.click(screen.getByText("View 2 completed orders"));
  expect(screen.getByText("Already completed")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Back to queue" }));
  fireEvent.click(screen.getByRole("button", { name: "Assign provider (5)" }));
  expect(screen.getByRole("dialog", { name: "Bulk action results" })).toBeInTheDocument();
  expect([...seen.values()].reduce((count, attempts) => count + attempts.length, 0)).toBe(5);
  fireEvent.click(screen.getByRole("button", { name: "Retry 2 unresolved orders" }));
  await waitFor(() => expect(app.onResolved).toHaveBeenLastCalledWith(["4", "5"]));
  expect(seen.get("1")).toHaveLength(1); expect(seen.get("2")).toHaveLength(1); expect(seen.get("3")).toHaveLength(1); expect(seen.has("6")).toBe(false);
  expect(seen.get("4")?.[0]).toBe(seen.get("4")?.[1]); expect(seen.get("5")?.[0]).toBe(seen.get("5")?.[1]);
});
