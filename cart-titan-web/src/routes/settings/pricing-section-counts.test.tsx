import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { api } from "../../shared/api/client";
import { SettingsPage } from "./SettingsPage";

vi.mock("../../shared/auth/AuthContext", () => ({ useAuth: () => ({ user: { permissions:["admin.settings"] } }) }));
vi.mock("../../shared/api/client", () => ({ api:vi.fn(), patchJson:vi.fn(), postJson:vi.fn() }));
afterEach(cleanup);

it("counts only the active pricing category, independently of a search filter", async () => {
  const items = [
    { id:"north", scope_type:"interstate_rate", area_label:"North Central", fulfillment_method_code:"delivery", customer_charge_amount:"7750", store_code:"uby" },
    { id:"south", scope_type:"interstate_rate", area_label:"South West", fulfillment_method_code:"delivery", customer_charge_amount:"5500", store_code:"uby" },
    { id:"pickup", scope_type:"pickup_point", area_label:"Lekki", fulfillment_method_code:"store_pickup", customer_charge_amount:"0", store_code:"uby" },
  ];
  vi.mocked(api).mockImplementation(async path => path === "/settings/pricing-rules" ? { items } : { items:[] });
  render(<QueryClientProvider client={new QueryClient({ defaultOptions:{queries:{retry:false}} })}><SettingsPage /></QueryClientProvider>);
  fireEvent.click(screen.getByRole("button", { name:/^Interstate prices/ }));
  await screen.findByText("North Central");
  expect(screen.getByRole("button", { name:/^Interstate prices/ })).toHaveTextContent(/^Interstate prices2$/);
  fireEvent.change(screen.getByPlaceholderText("Search carrier, region, store, or charge"), { target:{value:"North Central"} });
  expect(screen.queryByText("South West")).not.toBeInTheDocument();
  expect(screen.getByRole("button", { name:/^Interstate prices/ })).toHaveTextContent(/^Interstate prices2$/);
  fireEvent.click(screen.getByRole("button", { name:/^Pickup & locker prices/ }));
  await waitFor(() => expect(screen.getByRole("button", { name:/^Pickup & locker prices/ })).toHaveTextContent(/^Pickup & locker prices1$/));
});
