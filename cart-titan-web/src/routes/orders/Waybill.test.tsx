import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import type { OrderDetail } from "../../shared/api/types";
import { Waybill } from "./Waybill";

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });
const assignment: OrderDetail["assignments"][number] = {
  id:"assignment-1", provider_code:"fez", provider_mode:"sheet_update", assignment_status:"assigned",
  provider_reference:null, estimated_delivery_cost_amount:null, actual_delivery_cost_amount:null,
  assigned_at:"2026-10-19T12:00:00Z", note:null,
};
function show(canEdit = true, reference: string | null = null, status = 200) {
  const fetcher = vi.fn(async () => new Response(JSON.stringify(status === 200 ? {status:"waybill_saved"} : {detail:"Someone changed this waybill. Refresh the order."}), {status}));
  vi.stubGlobal("fetch", fetcher);
  render(<QueryClientProvider client={new QueryClient({defaultOptions:{queries:{retry:false},mutations:{retry:false}}})}>
    <Waybill orderId="order-1" assignment={{...assignment,provider_reference:reference}} canEdit={canEdit} />
  </QueryClientProvider>);
  return fetcher;
}
it("saves a waybill against the current assignment without changing fulfillment", async () => {
  const fetcher=show();
  fireEvent.click(screen.getByRole("button",{name:"Add waybill"}));
  fireEvent.change(screen.getByLabelText("Waybill number"),{target:{value:"  WB-123  "}});
  fireEvent.click(screen.getByRole("button",{name:"Save waybill"}));
  await waitFor(() => expect(fetcher).toHaveBeenCalledTimes(1));
  const [url,options]=fetcher.mock.calls[0] as unknown as [string,RequestInit];
  expect(url).toContain("/deliveries/order-1/waybill");
  expect(JSON.parse(String(options.body))).toEqual({assignment_id:"assignment-1",reference:"WB-123",expected_reference:null,note:null});
  await waitFor(() => expect(screen.queryByLabelText("Waybill number")).not.toBeInTheDocument());
});
it("requires a correction reason and keeps the entered value after a stale-edit error", async () => {
  const fetcher=show(true,"WB-OLD",409);
  fireEvent.click(screen.getByRole("button",{name:"Edit waybill"}));
  expect(screen.getByRole("button",{name:"Save waybill"})).toBeDisabled();
  fireEvent.change(screen.getByLabelText("Waybill number"),{target:{value:"WB-NEW"}});
  fireEvent.change(screen.getByLabelText("Reason for correction"),{target:{value:"Carrier receipt checked"}});
  fireEvent.click(screen.getByRole("button",{name:"Save waybill"}));
  expect(await screen.findByRole("alert")).toHaveTextContent("Someone changed this waybill");
  expect(screen.getByLabelText("Waybill number")).toHaveValue("WB-NEW");
  expect(fetcher).toHaveBeenCalledTimes(1);
  fireEvent.click(screen.getByRole("button", {name:"Refresh and review current waybill"}));
  await waitFor(() => expect(screen.queryByLabelText("Waybill number")).not.toBeInTheDocument());
  expect(screen.getByRole("button", {name:"Edit waybill"})).toBeInTheDocument();
});
it("shows recorded waybills without exposing edit controls to read-only staff", () => {
  show(false,"WB-READ");
  expect(screen.getByText("WB-READ")).toBeInTheDocument();
  expect(screen.queryByRole("button",{name:"Edit waybill"})).not.toBeInTheDocument();
});
