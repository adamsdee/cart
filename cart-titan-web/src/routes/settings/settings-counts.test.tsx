import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { api, patchJson } from "../../shared/api/client";
import { SettingsPage } from "./SettingsPage";

vi.mock("../../shared/auth/AuthContext", () => ({ useAuth: () => ({ user: { permissions:["admin.settings", "staff.manage"] } }) }));
vi.mock("../../shared/api/client", () => ({ api:vi.fn(), patchJson:vi.fn(), postJson:vi.fn() }));
afterEach(() => { cleanup(); vi.clearAllMocks(); });
const counts = { pricingRules:6, interstatePrices:12, providers:1, coverage:1680, deliveryRules:22, freeDelivery:7, fallbackRules:3, sameDayPolicies:2, users:25, integrations:4 };
const labels = ["Pickup & locker prices6", "Interstate prices12", "Delivery partners1", "Coverage1680", "Delivery rules22", "Free delivery7", "Fallback rules3", "Same-day policy2", "Users25", "Integrations4"];
const mount = () => render(<QueryClientProvider client={new QueryClient({defaultOptions:{queries:{retry:false}}})}><SettingsPage /></QueryClientProvider>);

it("loads every tab count before opening its directory and retains counts across navigation", async () => {
  vi.mocked(api).mockImplementation(async path => path === "/settings/counts" ? counts : path === "/settings/providers" ? {items:[{provider_code:"test",provider_name:"Test partner"}]} : {items:[]});
  mount();
  await waitFor(() => labels.forEach(label => expect(screen.getByRole("button", {name:label})).toBeInTheDocument()));
  expect(vi.mocked(api).mock.calls.map(call=>call[0])).not.toContain("/settings/coverage");
  fireEvent.click(screen.getByRole("button",{name:"Free delivery7"}));
  await waitFor(() => labels.forEach(label => expect(screen.getByRole("button", {name:label})).toBeInTheDocument()));
});

it("does not present an unloaded or failed count as zero", async () => {
  let rejectCounts: (error:Error)=>void = ()=>{};
  vi.mocked(api).mockImplementation(path => path === "/settings/counts" ? new Promise((_,reject)=>{rejectCounts=reject;}) : Promise.resolve({items:[]}));
  mount();
  expect(screen.getByRole("button",{name:/^Coverage/})).toHaveTextContent("Coverage…");
  rejectCounts(new Error("Count service unavailable"));
  await waitFor(()=>expect(screen.getByRole("button",{name:/^Coverage/})).toHaveTextContent("Coverage—"));
});


it("refreshes tab totals after adding a policy without reopening Settings", async () => {
  let policyCount = 7;
  vi.mocked(api).mockImplementation(async path => path === "/settings/counts" ? {...counts, freeDelivery:policyCount} : path === "/settings/free-delivery-policy/meta" ? {store_options:[{value:"uby",label:"UBY"}],channel_options:[{value:"woocommerce",label:"WooCommerce"}]} : {items:[]});
  vi.mocked(patchJson).mockImplementation(async () => { policyCount += 1; return {}; });
  mount();
  fireEvent.click(await screen.findByRole("button", {name:"Free delivery7"}));
  await waitFor(()=>expect(screen.getByRole("button", {name:"Add campaign"})).not.toBeDisabled());
  fireEvent.click(screen.getByRole("button", {name:"Add campaign"}));
  fireEvent.change(screen.getByLabelText("Policy name"), {target:{value:"New campaign"}});
  fireEvent.click(screen.getByRole("button", {name:"Save free delivery policy"}));
  await waitFor(() => expect(screen.getByRole("button", {name:"Free delivery8"})).toBeInTheDocument());
});
