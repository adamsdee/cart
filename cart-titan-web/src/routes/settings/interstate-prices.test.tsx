import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { api, patchJson } from "../../shared/api/client";
import { SettingsPage } from "./SettingsPage";

vi.mock("../../shared/auth/AuthContext", () => ({
  useAuth: () => ({ user: { id: "ops", role_codes: ["head_ops"], permissions: ["admin.settings"] } }),
}));
vi.mock("../../shared/api/client", () => ({ api: vi.fn(), patchJson: vi.fn(), postJson: vi.fn() }));
const rate = { id: "fez-nc", scope_type: "interstate_rate", area_label: "FEZ delivery — North Central", store_code: "uby", fulfillment_method_code: "delivery", currency_code: "NGN", customer_charge_amount: "7750.00", is_active: true, approval_status: "approved" };
const pickup = { id: "pickup", area_label: "Lekki pickup", store_code: "uby", fulfillment_method_code: "store_pickup", customer_charge_amount: "0.00" };
beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(api).mockImplementation(async (path) => {
    if (path === "/settings/pricing-rules") return { items: [rate, pickup] };
    if (path === "/settings/pricing-rules/fez-nc") return { ...rate, price_history: [{ previous_amount: "7500.00", new_amount: "7750.00", changed_by: "finance@buybetter.ng", changed_at: "2026-10-18T10:00:00Z" }] };
    return { items: [] };
  });
  vi.mocked(patchJson).mockResolvedValue(rate);
});
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

async function openRates() {
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><SettingsPage /></QueryClientProvider>);
  fireEvent.click(screen.getByRole("button", { name: /^Interstate prices/ }));
  await screen.findByText(rate.area_label);
}

it("separates interstate customer prices from pickup prices and saves only the amount", async () => {
  await openRates();
  expect(screen.queryByText(pickup.area_label)).not.toBeInTheDocument();
  expect(screen.getByText(/higher applicable charge/)).toBeInTheDocument();
  fireEvent.click(screen.getByText(rate.area_label));
  await screen.findByLabelText("Edit interstate price");
  fireEvent.change(await screen.findByLabelText("Customer charge (₦)"), { target: { value: "8000" } });
  expect(screen.getByLabelText("Price change history")).toHaveTextContent("finance@buybetter.ng");
  fireEvent.click(screen.getByRole("button", { name: "Save price" }));
  await waitFor(() => expect(patchJson).toHaveBeenCalledExactlyOnceWith("/settings/pricing-rules/fez-nc", { customer_charge_amount: "8000.00" }));
});

it("keeps interstate records out of the pickup list and rejects fractional interstate charges", async () => {
  vi.spyOn(window,"confirm").mockReturnValue(true);
  await openRates();
  fireEvent.click(screen.getByText(rate.area_label));
  fireEvent.change(await screen.findByLabelText("Customer charge (₦)"), { target: { value: "8000.50" } });
  expect(screen.getByRole("button", { name: "Save price" })).toBeDisabled();
  fireEvent.click(screen.getByRole("button", { name: "Close price editor" }));
  fireEvent.click(screen.getByRole("button", { name: /^Pickup & locker prices/ }));
  await screen.findByText(pickup.area_label);
  expect(screen.queryByText(rate.area_label)).not.toBeInTheDocument();
  expect(patchJson).not.toHaveBeenCalled();
});
