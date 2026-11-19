import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { api, patchJson, postJson } from "../../shared/api/client";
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
    if (path === "/settings/interstate-options/meta") return { store_options: [{value:"uby",label:"UBY Woo"},{value:"trr",label:"TRR Woo"}], provider_options: [{value:"gig",label:"GIG"}] };
    if (path === "/settings/pricing-rules") return { items: [rate, pickup] };
    if (path === "/settings/pricing-rules/fez-nc") return { ...rate, price_history: [{ previous_amount: "7500.00", new_amount: "7750.00", changed_by: "finance@buybetter.ng", changed_at: "2026-10-18T10:00:00Z" }] };
    return { items: [] };
  });
  vi.mocked(patchJson).mockResolvedValue(rate);
});

it("adds an interstate partner through a focused form and keeps the draft on a failed save", async () => {
  vi.mocked(postJson).mockRejectedValueOnce(new Error("This partner already has an interstate option for this store."));
  await openRates();
  fireEvent.click(screen.getByRole("button", { name: "Add interstate option" }));
  expect(screen.getByRole("button", {name:"Save option"})).toBeDisabled();
  fireEvent.change(await screen.findByLabelText("Store"), {target:{value:"uby"}});
  fireEvent.change(screen.getByLabelText("Delivery partner"), {target:{value:"gig"}});
  expect(screen.getByLabelText("Name at checkout")).toHaveValue("GIG");
  fireEvent.change(screen.getByLabelText("Name at checkout"), {target:{value:"GIG Logistics"}});
  fireEvent.change(screen.getByLabelText("Customer charge (₦)"), {target:{value:"12000.50"}});
  expect(screen.getByRole("button", {name:"Save option"})).toBeDisabled();
  fireEvent.change(screen.getByLabelText("Customer charge (₦)"), {target:{value:"12000"}});
  fireEvent.click(screen.getByRole("button", {name:"Save option"}));
  await screen.findByRole("alert");
  expect(screen.getByLabelText("Customer charge (₦)")).toHaveValue(12000);
  expect(screen.getByLabelText("Name at checkout")).toHaveValue("GIG Logistics");
  expect(postJson).toHaveBeenCalledExactlyOnceWith("/settings/interstate-options", {store_code:"uby",provider_code:"gig",checkout_label:"GIG Logistics",customer_charge_amount:"12000.00"});
  expect(patchJson).not.toHaveBeenCalled();
  vi.mocked(postJson).mockResolvedValueOnce({...rate,id:"gig"});
  fireEvent.click(screen.getByRole("button", {name:"Save option"}));
  await waitFor(() => expect(screen.queryByRole("button",{name:"Save option"})).not.toBeInTheDocument());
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
