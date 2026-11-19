import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { ReturnJourney } from "./ReturnJourney";

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });
const base = () => ({ attempt: 1, version: "2026-11-19T09:00:00Z", relevant: true, can_report_failed: false, can_receive: true, allowed: ["receive"], receipt: null, details: {}, lines: [{ id: "line", name: "Face wash", ordered: 2 }], pickup_routes: [], assignments: [], history: [] });
const start = (snapshot: object, writes: object[], fail = false) => {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  vi.stubGlobal("fetch", vi.fn(async (_url, options: RequestInit = {}) => {
    if (options.method === "POST") { writes.push(JSON.parse(String(options.body)));return new Response(JSON.stringify(fail ? { detail: "The order changed. Refresh and review." } : { status: "saved" }), { status: fail ? 409 : 200 }); }
    return new Response(JSON.stringify(snapshot));
  }));
  render(<QueryClientProvider client={client}><ReturnJourney orderId="parcel" status="delivery_exception" /></QueryClientProvider>);
  return client;
};

it("keeps physical confirmation separate from optional contents and freezes the reviewed attempt", async () => {
  const writes: object[] = [], state = base(); const client = start(state, writes, true);
  fireEvent.click(await screen.findByRole("button", { name: "Receive returned parcel" }));
  fireEvent.click(screen.getByLabelText("I physically received this parcel back."));
  fireEvent.change(screen.getByLabelText("Received at"), { target: { value: "Lekki warehouse" } });
  fireEvent.change(screen.getByLabelText("Parcel condition"), { target: { value: "intact" } });
  fireEvent.change(screen.getByLabelText("Reason / next step"), { target: { value: "Customer unavailable" } });
  client.setQueryData(["orders", "parcel", "return-journey"], { ...state, attempt: 2, version: "2026-11-19T10:00:00Z" });
  fireEvent.submit(screen.getByRole("form", { name: "Receive returned parcel" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("The order changed");
  expect(writes[0]).toMatchObject({ expected_attempt: 1, expected_version: state.version, physically_received: true, items: null, location: "Lekki warehouse" });
  expect(screen.getByLabelText("Reason / next step")).toHaveValue("Customer unavailable");
  fireEvent.submit(screen.getByRole("form", { name: "Receive returned parcel" }));
  await waitFor(() => expect(writes).toHaveLength(2));
  expect(writes[1]).toEqual(writes[0]);
  expect(screen.queryByLabelText(/Supporting photo/)).not.toBeInTheDocument();
});

it("sends explicit returned and damaged counts without assuming a missing parcel", async () => {
  const writes: object[] = [];start(base(), writes);
  fireEvent.click(await screen.findByRole("button", { name: "Receive returned parcel" }));
  fireEvent.click(screen.getByLabelText("I have counted the returned items (optional now)."));
  fireEvent.change(screen.getByLabelText("Received: Face wash"), { target: { value: "1" } });
  fireEvent.change(screen.getByLabelText("Damaged: Face wash"), { target: { value: "1" } });
  fireEvent.change(screen.getByLabelText("Parcel condition"), { target: { value: "damaged" } });
  fireEvent.change(screen.getByLabelText("Reason / next step"), { target: { value: "Only one came back" } });
  fireEvent.submit(screen.getByRole("form", { name: "Receive returned parcel" }));
  await waitFor(() => expect(writes).toHaveLength(1));
  expect(writes[0]).toMatchObject({ items: [{ line_id: "line", received: 1, damaged: 1 }] });
});

it("shows real carrier history while hiding return actions from read-only staff", async () => {
  start({ ...base(), allowed: [], assignments: [{ id: "old", provider: "fez", reference: "FIRST-WAYBILL", current: false, actual_cost: 2500, assigned_at: "2026-11-18T09:00:00Z" }] }, []);
  expect(await screen.findByText("Carrier history and costs")).toBeInTheDocument();
  expect(screen.getByText("Waybill: FIRST-WAYBILL")).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Receive returned parcel" })).not.toBeInTheDocument();
});
