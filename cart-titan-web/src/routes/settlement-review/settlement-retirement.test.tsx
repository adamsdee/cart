import type { ReactNode } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, cleanup } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";
import { AuthProvider } from "../../shared/auth/AuthContext";
import { FinanceReviewPage } from "../finance-review/FinanceReviewPage";
import { SettlementReviewPage } from "./SettlementReviewPage";
import { routes } from "../../app/access";

const user = {id:"1",name:"Finance",email:"finance@example.invalid",role_codes:["finance_lead"],
  permissions:["queue.read","payment_verification.review","settlement_status.read"],
  settlement_workspace_retired:true,settlement_odoo_url:"https://example.odoo.com/odoo/provider-settlements"};

afterEach(()=>{cleanup();vi.unstubAllGlobals();});

function renderRetired(page: ReactNode, path:string) {
  const seen:string[]=[];
  vi.stubGlobal("fetch",vi.fn(async (input:RequestInfo|URL)=>{
    const url=String(input);seen.push(url);
    return new Response(JSON.stringify(url.includes("/auth/me") ? user : {items:[],total:0}),{status:200,headers:{"Content-Type":"application/json"}});
  }));
  render(<QueryClientProvider client={new QueryClient({defaultOptions:{queries:{retry:false}}})}>
    <AuthProvider><MemoryRouter initialEntries={[path]}>{page}</MemoryRouter></AuthProvider>
  </QueryClientProvider>);
  return seen;
}

it("old settlement URL leads Finance to Odoo without fetching settlement data",async()=>{
  const seen=renderRetired(<SettlementReviewPage/>,"/settlement-review");
  expect(await screen.findByRole("heading",{name:"Settlements are managed in Odoo"})).toBeInTheDocument();
  expect(screen.getByRole("link",{name:"Open Odoo settlements"})).toHaveAttribute("href",user.settlement_odoo_url);
  expect(seen.some(url=>url.includes("/settlements")||url.includes("/settlement-accounts"))).toBe(false);
});

it("old Finance settlement tab uses the same native handoff",async()=>{
  const seen=renderRetired(<FinanceReviewPage/>,"/finance-review?tab=settlements");
  expect(await screen.findByRole("link",{name:"Open Odoo settlements"})).toBeInTheDocument();
  expect(screen.queryByRole("button",{name:"Post to Odoo"})).not.toBeInTheDocument();
  expect(seen.some(url=>url.includes("/settlements"))).toBe(false);
});

it("removes the duplicate navigation while keeping the order Finance lane",()=>{
  expect(routes.find(route=>route.key==="settlementBatches")?.canAccess(user)).toBe(false);
  expect(routes.find(route=>route.key==="financeReview")?.canAccess(user)).toBe(true);
});
