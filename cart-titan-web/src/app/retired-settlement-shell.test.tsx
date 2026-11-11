import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";
import { AuthProvider } from "../shared/auth/AuthContext";
import { FinanceReviewPage } from "../routes/finance-review/FinanceReviewPage";
import { SettlementReviewPage } from "../routes/settlement-review/SettlementReviewPage";
import { AppShell } from "./AppShell";

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

const paths = [
  "/finance-review?tab=settlements",
  "/finance-review?payout=old&tab=settlements",
  "/settlement-review",
  "/settlement-review/?payout=old",
  "/SETTLEMENT-REVIEW",
  "/FINANCE-REVIEW?tab=settlements",
  "/%73ettlement-review",
  "/finance-%72eview?tab=settlements",
];

function open(path: string, finance: boolean) {
  const seen: string[] = [];
  const user = { id: "qa", name: "Synthetic reviewer", email: "qa@example.invalid", role_codes: [],
    permissions: finance ? ["queue.read", "payment_verification.review"] : ["queue.read"],
    settlement_workspace_retired: true, settlement_odoo_url: "https://example.odoo.com/odoo/provider-settlements" };
  vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
    const url = String(input); seen.push(url);
    return new Response(JSON.stringify(url.includes("/auth/me") ? user : { needs_attention: 3 }),
      { status: 200, headers: { "Content-Type": "application/json" } });
  }));
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <AuthProvider><MemoryRouter initialEntries={[path]}><Routes><Route element={<AppShell />}>
      <Route path="finance-review" element={<FinanceReviewPage />} />
      <Route path="settlement-review" element={<SettlementReviewPage />} />
    </Route></Routes></MemoryRouter></AuthProvider>
  </QueryClientProvider>);
  return seen;
}

it.each(paths)("Finance can open the native handoff through the full shell: %s", async path => {
  const seen = open(path, true);
  expect(await screen.findByRole("heading", { name: "Settlements are managed in Odoo" })).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Open Odoo settlements" })).toHaveAttribute("href", "https://example.odoo.com/odoo/provider-settlements");
  expect(screen.queryByRole("button", { name: "Settlement batches" })).not.toBeInTheDocument();
  expect(screen.getByRole("button", { name: /^Finance review/ })).toBeInTheDocument();
  expect(seen.some(url => url.includes("/settlements") || url.includes("/settlement-accounts"))).toBe(false);
});

it.each(paths)("unrelated staff remain restricted through the full shell: %s", async path => {
  const seen = open(path, false);
  expect(await screen.findByRole("heading", { name: "Restricted workspace" })).toBeInTheDocument();
  expect(screen.queryByRole("link", { name: "Open Odoo settlements" })).not.toBeInTheDocument();
  expect(seen.some(url => url.includes("/settlements") || url.includes("/settlement-accounts"))).toBe(false);
});
