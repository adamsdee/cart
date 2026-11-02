import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";
import { AuthProvider } from "../../shared/auth/AuthContext";
import type { AuthUser, QueueResponse } from "../../shared/api/types";
import { OperationalQueueRoute } from "./OperationalQueueRoute";

const fullAccessUser: AuthUser = {
  id: "user-1",
  email: "ops@example.com",
  name: "Ops User",
  role_codes: ["head_ops"],
  permissions: ["queue.read", "order.read", "print_batch.create"],
};

const orderId = "11111111-1111-1111-1111-111111111111";

const emptyQueue: QueueResponse = {
  buckets: [{ key: "needs_printing", label: "Needs printing", count: 0, is_visible: true }],
  active_bucket: "needs_printing",
  fulfillment_filters: [],
  service_level_filters: [],
  items: [],
  total: 0,
  limit: 25,
  offset: 0,
};

afterEach(() => { cleanup(); vi.restoreAllMocks(); vi.unstubAllGlobals(); });

const mount = (kind: "orders" | "logistics" | "finance") => {
  const path = kind === "finance" ? "/finance-review" : `/${kind}`;
  const fetchMock = vi.fn(async (input: RequestInfo | URL, _init?: RequestInit) => {
    const pathname = new URL(String(input), "http://localhost").pathname.replace(/^\/api/, "");
    const data = pathname === "/auth/me" ? fullAccessUser : { ...emptyQueue, active_bucket: kind === "logistics" ? "ready" : "needs_printing" };
    return new Response(JSON.stringify(data), { headers: { "Content-Type": "application/json" } });
  });
  vi.stubGlobal("fetch", fetchMock);
  const router = createMemoryRouter([{ path: "*", element: <OperationalQueueRoute kind={kind} /> }], { initialEntries: [path] });
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(<QueryClientProvider client={client}><AuthProvider><RouterProvider router={router} /></AuthProvider></QueryClientProvider>);
  return { router, fetchMock, path };
};

it.each(["orders", "logistics", "finance"] as const)("opens the scanned order in the %s workspace on Enter without changing its workflow", async kind => {
  const { router, fetchMock, path } = mount(kind);
  const input = await screen.findByRole("searchbox");
  fireEvent.change(input, { target: { value: `https://orders.buybetter.ng/orders/${orderId}` } });
  expect(input).toHaveValue(orderId);
  fireEvent.keyDown(input, { key: "Enter" });
  await waitFor(() => expect(router.state.location.pathname).toBe(`${path}/${orderId}`));
  expect(fetchMock.mock.calls.every(call => !(call[1] as RequestInit | undefined)?.method || (call[1] as RequestInit).method === "GET")).toBe(true);
});

it.each([orderId, `https://orders-staging.buybetter.ng/orders/${orderId}`, `/orders/${orderId}`])("accepts an existing Cart ID or protected slip URL: %s", async scan => {
  const { router } = mount("orders");
  const input = await screen.findByRole("searchbox");
  fireEvent.change(input, { target: { value: scan } });
  fireEvent.keyDown(input, { key: "Enter" });
  await waitFor(() => expect(router.state.location.pathname).toBe(`/orders/${orderId}`));
});

it.each(["546541", "customer@example.test", `https://untrusted.example/orders/${orderId}`, "javascript:alert(1)", `/orders/${orderId}/unexpected`])("retains ordinary search instead of opening an unrecognised scan: %s", async scan => {
  const { router, path } = mount("orders");
  const input = await screen.findByRole("searchbox");
  fireEvent.change(input, { target: { value: scan } });
  fireEvent.keyDown(input, { key: "Enter" });
  expect(router.state.location.pathname).toBe(path);
});
