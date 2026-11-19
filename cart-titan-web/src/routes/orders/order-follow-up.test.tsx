import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";
import { OrderFollowUp } from "./OrderFollowUp";
afterEach(()=>{cleanup();vi.unstubAllGlobals();});
it("saves an unassigned undated next action without changing fulfilment",async()=>{
  const writes: Array<{url:string;body:Record<string,unknown>}> = [];
  vi.stubGlobal("fetch",vi.fn(async(url:string,options?:RequestInit)=>{
    if(options?.method==="POST"){writes.push({url,body:JSON.parse(String(options.body))});return new Response(JSON.stringify({status:"saved"}));}
    return new Response(JSON.stringify(url.endsWith("/owners")?{items:[{id:1,name:"Example staff",email:"example@example.invalid"}]}:{item:null,can_manage:true,history:[]}));
  }));
  render(<MemoryRouter><QueryClientProvider client={new QueryClient({defaultOptions:{queries:{retry:false}}})}><OrderFollowUp orderId="demo"/></QueryClientProvider></MemoryRouter>);
  fireEvent.click(await screen.findByText("Assign follow-up"));
  fireEvent.change(screen.getByLabelText("Next action"),{target:{value:"Call the rider"}});
  await waitFor(()=>expect(screen.getByText("Save follow-up")).not.toBeDisabled());
  fireEvent.click(screen.getByText("Save follow-up"));
  await waitFor(()=>expect(writes).toHaveLength(1));
  expect(writes[0].url).toBe("/api/orders/demo/follow-up");
  expect(writes[0].body).toMatchObject({next_action:"Call the rider",owner_user_id:null,follow_up_at:null,expected_revision:0,state:"open"});
});
it("retains the original revision and typed action after a stale save",async()=>{
  const writes: Array<Record<string,unknown>>=[];
  const item={order_id:"demo",owner_user_id:null,owner_name:null,owner_active:null,next_action:"Old action",follow_up_at:null,state:"open",overdue:false,revision:4,updated_by:"Example lead",updated_at:"2026-11-19T10:00:00Z"};
  vi.stubGlobal("fetch",vi.fn(async(url:string,options?:RequestInit)=>{
    if(options?.method==="POST"){writes.push(JSON.parse(String(options.body)));return new Response(JSON.stringify({detail:"The follow-up changed. Refresh and review it before saving."}),{status:409});}
    return new Response(JSON.stringify(url.endsWith("/owners")?{items:[]}:{item,can_manage:true,history:[]}));
  }));
  render(<MemoryRouter><QueryClientProvider client={new QueryClient({defaultOptions:{queries:{retry:false}}})}><OrderFollowUp orderId="demo"/></QueryClientProvider></MemoryRouter>);
  fireEvent.click(await screen.findByText("Change follow-up"));
  fireEvent.change(screen.getByLabelText("Next action"),{target:{value:"My updated action"}});
  await waitFor(()=>expect(screen.getByText("Save follow-up")).not.toBeDisabled());
  fireEvent.click(screen.getByText("Save follow-up"));
  await screen.findByRole("alert");
  expect(screen.getByLabelText("Next action")).toHaveValue("My updated action");
  expect(writes[0].expected_revision).toBe(4);
});
