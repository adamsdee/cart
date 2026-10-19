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
import { NewDeliveryPage } from "./NewDeliveryPage";
vi.mock("../../shared/auth/AuthContext", () => ({
  useAuth: () => ({ user: { permissions: ["provider.assign"] } }),
}));
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});
const sale = {
  source_ref: "pos_order:41",
  revision: "a".repeat(64),
  receipt_number: "Lekki 0041",
  branch: "Lekki",
  placed_at: "2026-10-17T23:30:00Z",
  currency: "NGN",
  total: "11000",
  customer: { name: "Fixture", phone: "08000000000", email: "" },
  address: { address_1: "1 Test Street", address_2: "", city: "Lagos" },
  lines: [
    {
      source_line_id: "8",
      sku: "SKU012",
      name: "Product",
      quantity: "2",
      line_total: "11000",
    },
  ],
  existing_order_id: null,
};
function show(existing: string | null = null) {
  const fetcher = vi.fn(
    async (url: string, options?: RequestInit) =>
      new Response(
        JSON.stringify(
          options?.method === "POST"
            ? { detail: "The source sale changed. Look up the receipt again." }
            : url.includes("/areas")
              ? { items: [{ code: "yaba", label: "Yaba", state_code: "LA" }] }
              : { ...sale, existing_order_id: existing },
        ),
        { status: options?.method === "POST" ? 409 : 200 },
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
        <NewDeliveryPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
  return fetcher;
}
it("reviews the paid source and submits only delivery fields with its revision", async () => {
  const fetcher = show();
  fireEvent.change(screen.getByLabelText("POS receipt number"), {
    target: { value: "Lekki 0041" },
  });
  fireEvent.click(screen.getByText("Find sale"));
  expect(
    await screen.findByRole("heading", { name: "Lekki 0041" }),
  ).toBeInTheDocument();
  expect(screen.queryByLabelText("Price")).not.toBeInTheDocument();
  await screen.findByRole("option", { name: "Yaba · LA" });
  fireEvent.change(screen.getByLabelText("Delivery area"), {
    target: { value: "yaba" },
  });
  fireEvent.click(screen.getByRole("checkbox"));
  fireEvent.click(screen.getByText("Create delivery"));
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "source sale changed",
  );
  const post = fetcher.mock.calls.find(
    ([, options]) => options?.method === "POST",
  );
  expect(JSON.parse(String(post?.[1]?.body))).toMatchObject({
    source_ref: "pos_order:41",
    revision: sale.revision,
    goods_at_buybetter: true,
    area_code: "yaba",
    address_1: "1 Test Street",
  });
  expect(JSON.parse(String(post?.[1]?.body))).not.toHaveProperty("total");
  expect(screen.getByLabelText("Street address")).toHaveValue("1 Test Street");
});
it("opens an existing delivery instead of offering another creation", async () => {
  show("existing-order");
  fireEvent.change(screen.getByLabelText("POS receipt number"), {
    target: { value: "Lekki 0041" },
  });
  fireEvent.click(screen.getByText("Find sale"));
  expect(await screen.findByText("Open delivery")).toHaveAttribute(
    "href",
    "/logistics/existing-order",
  );
  expect(screen.queryByText("Create delivery")).not.toBeInTheDocument();
});
