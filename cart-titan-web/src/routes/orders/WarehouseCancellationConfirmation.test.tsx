import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { postJson } from "../../shared/api/client";
import { WarehouseCancellationConfirmation, type WarehouseReview } from "./WarehouseCancellationConfirmation";

vi.mock("../../shared/api/client", () => ({ postJson: vi.fn() }));
afterEach(() => { cleanup(); vi.resetAllMocks(); });
const review: WarehouseReview = { required: true, decision_hash: "approved-decision", items: [
  { line_ref: "11", name: "Original wash", sku: "WASH", ordered_quantity: 2, reported_missing_quantity: 1 },
  { line_ref: "12", name: "Original lotion", sku: "LOTION", ordered_quantity: 1, reported_missing_quantity: 0 },
] };

function show(allowed = true) {
  render(<QueryClientProvider client={new QueryClient()}><WarehouseCancellationConfirmation review={review}
    orderId="order-1" allowed={allowed} disabled={false} refresh={vi.fn().mockResolvedValue(undefined)} onBusyChange={vi.fn()} />
  </QueryClientProvider>);
}

it("requires explicit quantities, physical evidence and consent without counting missing goods", async () => {
  vi.mocked(postJson).mockResolvedValue({});
  show();
  const submit = screen.getByRole("button", { name: "Confirm goods present" });
  expect(submit).toBeDisabled();
  const wash = screen.getByRole("spinbutton", { name: /Physically present · Original wash/ });
  const lotion = screen.getByRole("spinbutton", { name: /Physically present · Original lotion/ });
  fireEvent.change(wash, { target: { value: "2" } });
  fireEvent.change(lotion, { target: { value: "1" } });
  fireEvent.change(screen.getByLabelText("Where were the goods checked?"), { target: { value: "Checked packing shelf" } });
  fireEvent.click(screen.getByRole("checkbox"));
  expect(submit).toBeDisabled();
  fireEvent.change(wash, { target: { value: "1" } });
  expect(submit).toBeEnabled();
  fireEvent.submit(screen.getByRole("form", { name: "Warehouse physical stock check" }));
  await waitFor(() => expect(postJson).toHaveBeenCalledOnce());
  expect(postJson).toHaveBeenCalledWith("/orders/order-1/stock-resolutions/warehouse-confirmation", {
    decision_hash: "approved-decision", confirmed: true, note: "Checked packing shelf",
    items: [{ line_ref: "11", quantity_present: 1 }, { line_ref: "12", quantity_present: 1 }],
  });
});

it("shows the Warehouse requirement to other roles without offering confirmation", () => {
  show(false);
  expect(screen.getByText(/Waiting for Warehouse/)).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Confirm goods present" })).not.toBeInTheDocument();
  expect(postJson).not.toHaveBeenCalled();
});
