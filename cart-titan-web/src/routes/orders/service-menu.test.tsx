import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, useLocation, useNavigate } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";
import { api } from "../../shared/api/client";
import { OperationalQueueRoute } from "./OperationalQueueRoute";

vi.mock("../../shared/auth/AuthContext", () => ({useAuth:()=>({user:{permissions:[]}})}));
vi.mock("../../shared/api/client", () => ({api:vi.fn(),postJson:vi.fn()}));
afterEach(()=>{cleanup();vi.clearAllMocks();});
const queue = {items:[], total:12, limit:100,offset:0,buckets:[],
 service_level_filters:[{key:"all",label:"All service levels",count:12},{key:"same_day",label:"Same-day",count:2},{key:"standard",label:"Standard",count:2},{key:"extended",label:"Extended",count:3}],
 route_filters:[{key:"all",label:"All routes",count:12},{key:"lekki_pickup",label:"Lekki pickup",count:1},{key:"surulere_pickup",label:"Surulere pickup",count:1},{key:"lekki_locker",label:"Lekki smart locker",count:1},{key:"fez_locker",label:"FEZ locker",count:2},{key:"lagos_mainland",label:"Mainland",count:3},{key:"lagos_island",label:"Island",count:3},{key:"interstate",label:"Interstate",count:3}],
};
const Location = ()=>{const navigate=useNavigate();return <><output data-testid="location">{useLocation().search}</output><button onClick={()=>navigate(-1)}>Test back</button></>};
function mount(kind:"orders"|"logistics"|"finance"="orders", query=""){
 vi.mocked(api).mockResolvedValue(queue);
 render(<QueryClientProvider client={new QueryClient({defaultOptions:{queries:{retry:false}}})}><MemoryRouter initialEntries={[`/${kind}${query}`]}><Location/><OperationalQueueRoute kind={kind}/></MemoryRouter></QueryClientProvider>);
}
const params=()=>new URLSearchParams(screen.getByTestId("location").textContent||"");

it.each(["orders","logistics"] as const)("combines the existing speed and route choices in one grouped Service menu for %s", async kind=>{
 mount(kind);
 const summary=await screen.findByText("Service: All");
 fireEvent.click(summary);
 const menu=within(summary.closest("details")!);
 expect(screen.queryByText(/^Route\/zone:/)).not.toBeInTheDocument();
 ["Delivery speed","Delivery area","Pickup and lockers"].forEach(group=>expect(menu.getByText(group)).toBeInTheDocument());
 ["Same-day","Standard","Extended","Mainland","Island","Interstate","Lekki pickup","Surulere pickup","Lekki smart locker","FEZ locker"].forEach(label=>expect(menu.getByLabelText(new RegExp(`^${label}`))).toBeInTheDocument());
 expect(menu.getByRole("button",{name:/^All\s*12$/})).toBeInTheDocument();
});

it("preserves old URLs, changes both dimensions atomically, and resets only Service and pagination", async()=>{
 mount("orders","?service_level=same_day&route_filter=lagos_island&offset=100&provider_filter=fez&fulfillment=delivery&search=training&owner_filter=my_work&date_from=2026-11-01");
 const summary=await screen.findByText("Service: Same-day, Island");fireEvent.click(summary);
 fireEvent.click(within(summary.closest("details")!).getByLabelText(/^Extended/));
 await waitFor(()=>expect(params().get("service_level")).toBe("same_day,extended"));
 expect(params().get("route_filter")).toBe("lagos_island");expect(params().has("offset")).toBe(false);
 expect(params().get("provider_filter")).toBe("fez");expect(params().get("date_from")).toBe("2026-11-01");
 expect(params().get("search")).toBe("training");expect(params().get("fulfillment")).toBe("delivery");expect(params().get("owner_filter")).toBe("my_work");
 fireEvent.click(screen.getByRole("button",{name:/^All\s*12$/}));
 await waitFor(()=>expect(params().has("service_level")).toBe(false));expect(params().has("route_filter")).toBe(false);
 expect(params().get("provider_filter")).toBe("fez");
 fireEvent.click(screen.getByRole("button",{name:"Test back"}));
 await screen.findByText("Service: Same-day, Extended +1");
 expect(params().get("route_filter")).toBe("lagos_island");
});

it("does not add Service controls to Finance", async()=>{
 mount("finance");await waitFor(()=>expect(api).toHaveBeenCalled());
 expect(screen.queryByText(/^Service:/)).not.toBeInTheDocument();expect(screen.queryByText(/^Route\/zone:/)).not.toBeInTheDocument();
});
