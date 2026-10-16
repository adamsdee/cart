import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, useLocation } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";
import { OperationalQueueRoute } from "./orders/OperationalQueueRoute";

vi.mock("../shared/auth/AuthContext", () => ({ useAuth: () => ({ user: { permissions: [] } }) }));
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });
const Location = () => <output data-testid="location">{useLocation().search}</output>;
const openQueue = (kind: "orders" | "logistics" | "finance", search: string) => {
  vi.stubGlobal("fetch", vi.fn(async (input: string) => {
    const params = new URL(input, "https://example.test").searchParams;
    return new Response(JSON.stringify({ items: [], total: 250, limit: 100, offset: Number(params.get("offset") || 0),
      buckets: [{ key: "needs_attention", label: "Needs attention", count: 250 }, { key: "ready", label: "Ready", count: 0 }] }), { status: 200 });
  }));
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <MemoryRouter initialEntries={[`/${kind}${search}`]}><Location /><OperationalQueueRoute kind={kind} /></MemoryRouter>
  </QueryClientProvider>);
};
const location = () => new URLSearchParams(screen.getByTestId("location").textContent || "");

it.each(["orders", "logistics", "finance"] as const)("cleans existing zero offsets in %s without dropping filters", async kind => {
  openQueue(kind, "?bucket=needs_attention&offset=0&fulfillment=delivery");
  await waitFor(() => expect(location().has("offset")).toBe(false));
  expect(location().get("bucket")).toBe("needs_attention");
  expect(location().get("fulfillment")).toBe("delivery");
});

it("keeps later-page offsets and removes offset when returning to page one", async () => {
  openQueue("logistics", "?bucket=needs_attention");
  fireEvent.click(await screen.findByRole("button", { name: "Next page" }));
  await waitFor(() => expect(location().get("offset")).toBe("100"));
  await waitFor(() => expect(fetch).toHaveBeenCalledWith(expect.stringContaining("offset=100"), expect.anything()));
  fireEvent.click(screen.getByRole("button", { name: "Previous page" }));
  await waitFor(() => expect(location().has("offset")).toBe(false));
});

it("resets pagination without adding offset when changing buckets", async () => {
  openQueue("logistics", "?bucket=needs_attention&offset=100");
  fireEvent.click(await screen.findByRole("button", { name: /^Ready/ }));
  await waitFor(() => expect(location().get("bucket")).toBe("ready"));
  expect(location().has("offset")).toBe(false);
});

it("resets pagination without adding offset when searching", async () => {
  openQueue("logistics", "?bucket=needs_attention&offset=100");
  fireEvent.change(await screen.findByRole("searchbox"), { target: { value: "543283" } });
  await waitFor(() => expect(location().get("search")).toBe("543283"));
  expect(location().has("offset")).toBe(false);
});
