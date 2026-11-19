import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";
import { LogisticsReportPage } from "./LogisticsReportPage";
const access = vi.hoisted(() => ({
  permissions: ["queue.read", "order.read"],
}));
vi.mock("../../shared/auth/AuthContext", () => ({
  useAuth: () => ({ user: access }),
}));
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  access.permissions = ["queue.read", "order.read"];
});
const report = {
  as_of: "2026-11-19T10:00:00Z",
  start: "2026-11-13",
  through: "2026-11-19",
  current_total: 5,
  current_by_provider: [
    {
      provider: "fez",
      preparing: 1,
      in_progress: 2,
      held: 1,
      received_back: 1,
    },
  ],
  recorded_outcomes: {
    delivered_provider_assignments: 3,
    delivered_by_provider: [{ provider: "fez", delivered_assignments: 3 }],
    collected_orders: 1,
    physical_receipts: 2,
  },
  limits: [],
};
function show() {
  const fetcher = vi.fn(
    async (url: string) =>
      new Response(
        JSON.stringify(
          url.includes("/consult-intake") ? { detail: "Unavailable" } : report,
        ),
        { status: url.includes("/consult-intake") ? 503 : 200 },
      ),
  );
  vi.stubGlobal("fetch", fetcher);
  render(
    <QueryClientProvider
      client={
        new QueryClient({ defaultOptions: { queries: { retry: false } } })
      }
    >
      <MemoryRouter>
        <LogisticsReportPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
  return fetcher;
}
it("separates all-date current work from Lagos-window recorded outcomes", async () => {
  const fetcher = show();
  await screen.findByRole("heading", { name: "Current work · all dates" });
  expect(
    screen.getByRole("heading", { name: "Recorded outcomes · selected dates" }),
  ).toBeInTheDocument();
  expect(
    screen.getByText(/dates filter recorded outcomes only/),
  ).toBeInTheDocument();
  expect(screen.getByText("Received back")).toBeInTheDocument();
  fireEvent.change(screen.getByLabelText("From"), {
    target: { value: "2026-11-01" },
  });
  await waitFor(() =>
    expect(
      fetcher.mock.calls.some((call) => call[0].includes("start=2026-11-01")),
    ).toBe(true),
  );
  expect(
    fetcher.mock.calls.some((call) => call[0].includes("/consult-intake")),
  ).toBe(false);
});
it("shows an unavailable native sale connection without manufacturing a zero count", async () => {
  access.permissions.push("consult_sale.read");
  show();
  await screen.findByText(
    "Odoo sales are unavailable. No pending-sale count is assumed.",
  );
  expect(
    screen.queryByText(/need sale, payment or stock review within/),
  ).not.toBeInTheDocument();
  expect(screen.queryByText("Open WhatsApp sales")).not.toBeInTheDocument();
});
it("does not query report data for an account without order and queue access", () => {
  access.permissions = [];
  const fetcher = show();
  expect(
    screen.getByText("You need queue and order access to view this report."),
  ).toBeInTheDocument();
  expect(fetcher).not.toHaveBeenCalled();
});
