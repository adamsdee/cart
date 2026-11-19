import { QueryClient,QueryClientProvider } from "@tanstack/react-query";
import { cleanup,fireEvent,render,screen,waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach,expect,it,vi } from "vitest";
import { FollowUpsPage } from "./FollowUpsPage";
const auth=vi.hoisted(()=>({permissions:["order.read","provider.assign"],role_codes:["logistics_coordinator"]}));
vi.mock("../../shared/auth/AuthContext",()=>({useAuth:()=>({user:auth})}));
afterEach(()=>{cleanup();vi.unstubAllGlobals();auth.permissions=["order.read","provider.assign"];});
function show(){
 const fetcher=vi.fn(async()=>new Response(JSON.stringify({total:1,items:[{order_id:"held",external_order_ref:"DEMO-HELD",current_status:"delivery_exception",next_action:null,owner_name:null,follow_up_at:null,overdue:false,follow_up_recorded:false}]})));
 vi.stubGlobal("fetch",fetcher);
 render(<MemoryRouter initialEntries={["/follow-ups?view=unassigned"]}><QueryClientProvider client={new QueryClient({defaultOptions:{queries:{retry:false}}})}><FollowUpsPage/></QueryClientProvider></MemoryRouter>);
 return fetcher;
}
it("includes exceptions without a saved task and keeps responsibility filters distinct",async()=>{
 const fetcher=show();
 await screen.findByRole("link",{name:"DEMO-HELD"});
 expect(screen.getByText(/No follow-up recorded/)).toBeInTheDocument();
 expect(screen.getByRole("button",{name:"Unassigned"})).toHaveAttribute("aria-pressed","true");
 expect(screen.getByRole("link",{name:"DEMO-HELD"})).toHaveAttribute("href","/orders/held#sec-follow-up");
 fireEvent.click(screen.getByRole("button",{name:"Mine"}));
 await waitFor(()=>expect(fetcher).toHaveBeenLastCalledWith(expect.stringContaining("filter=mine"),expect.anything()));
});
it("does not fetch or expose the view without order access, including filtered URLs",()=>{
 auth.permissions=[];const fetcher=show();
 expect(screen.getByText("You need order access to view follow-ups.")).toBeInTheDocument();
 expect(fetcher).not.toHaveBeenCalled();
});
