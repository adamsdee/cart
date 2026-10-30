import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";
import { OperationalQueueRoute } from "./OperationalQueueRoute";

vi.mock("../../shared/auth/AuthContext", () => ({useAuth:() => ({user:{permissions:["queue.read","order.read"]}})}));
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

it("shows the purchase date and filters carrier work on the server while clearing selection", async () => {
  const row={id:"order-1",external_order_ref:"WOO-1",customer_name:"Fixture",current_status:"ready",channel_code:"ECOM",route_code:"standard_delivery",order_total_amount:1000,payment_state:"cleared",is_actionable:true,item_count:1,latest_operational_event_at:"2026-10-19T12:00:00Z",placed_at:"2026-10-17T23:30:00Z",latest_provider_name:"Fez",latest_provider_code:"fez",proof_status:"not_required",bucket:"ready"};
  const payload={buckets:[{key:"ready",label:"Ready",count:1,is_visible:true}],active_bucket:"ready",fulfillment_filters:[],provider_filters:[{key:"unassigned",label:"Unassigned"},{key:"fez",label:"Fez"}],items:[row],total:1,limit:100,offset:0};
  const fetcher=vi.fn(async (url: string) => new Response(JSON.stringify(url.includes("/workflow/") ? {items:[]} : payload),{status:200}));
  vi.stubGlobal("fetch",fetcher);
  render(<QueryClientProvider client={new QueryClient({defaultOptions:{queries:{retry:false}}})}><MemoryRouter initialEntries={["/logistics"]}><OperationalQueueRoute kind="logistics" /></MemoryRouter></QueryClientProvider>);
  expect(await screen.findByText(/Placed 18 Oct 2026/)).toBeInTheDocument();
  expect(screen.getByText("Provider: All")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("checkbox",{name:"Select WOO-1"}));
  expect(screen.getByRole("checkbox",{name:"Select WOO-1"})).toBeChecked();
  fireEvent.click(screen.getByLabelText("Fez"));
  await waitFor(() => expect(fetcher.mock.calls.some(([url])=>url.includes("provider_filter=fez"))).toBe(true));
  await waitFor(() => expect(screen.getByRole("checkbox",{name:"Select WOO-1"})).not.toBeChecked());
});
