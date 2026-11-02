import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { api, patchJson } from "../../shared/api/client";
import { SettingsPage } from "./SettingsPage";

vi.mock("../../shared/auth/AuthContext", () => ({ useAuth: () => ({ user: { permissions: ["admin.settings"] } }) }));
vi.mock("../../shared/api/client", () => ({ api: vi.fn(), patchJson: vi.fn(), postJson: vi.fn() }));
afterEach(() => { cleanup(); vi.clearAllMocks(); vi.unstubAllEnvs(); });

const original = {
  id: "11111111-1111-1111-1111-111111111111", policy_name: "Existing campaign",
  store_code: "trr", channel_code: "woocommerce", is_enabled: true,
  threshold_amount: "120000.00", currency_code: "NGN",
  effective_from: "2026-10-01T09:00:00Z", effective_to: "2026-12-31T18:00:00Z", notes: "Keep this history",
};

function mount(overrides: Partial<typeof original> = {}) {
  const records = [{ ...original, ...overrides }];
  vi.mocked(api).mockImplementation(async path => path === "/settings/free-delivery-policy"
    ? { items: records.map(row => ({ ...row })), total: records.length }
    : { items: [] });
  vi.mocked(patchJson).mockImplementation(async (_path, input) => {
    const body = input as Record<string, unknown>;
    const row = records.find(row => row.id === body.policy_id);
    if (row) Object.assign(row, body);
    else records.push({ ...original, ...body, id: "22222222-2222-2222-2222-222222222222" });
    return row || records.at(-1);
  });
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(<QueryClientProvider client={client}><SettingsPage /></QueryClientProvider>);
  fireEvent.click(screen.getByRole("button", { name: /^Free delivery/ }));
  return { records, client };
}

it("turns off the selected existing policy without creating a replacement", async () => {
  const { records } = mount();
  fireEvent.click(await screen.findByText("Existing campaign"));
  fireEvent.click(screen.getByRole("button", { name: "Off", exact: true }));
  fireEvent.click(screen.getByRole("button", { name: "Save free delivery policy" }));
  await waitFor(() => expect(patchJson).toHaveBeenCalled());
  expect(patchJson).toHaveBeenCalledWith("/settings/free-delivery-policy", expect.objectContaining({
    policy_id: original.id, is_enabled: false, threshold_amount: "120000.00", notes: "Keep this history",
  }));
  expect(records).toHaveLength(1);
  expect(records[0].id).toBe(original.id);
  expect(records[0].is_enabled).toBe(false);
});

it("edits dates on the same policy across repeated saves", async () => {
  const { records } = mount();
  for (const end of ["2026-12-12T18:00", "2026-12-20T18:00"]) {
    fireEvent.click(await screen.findByText("Existing campaign"));
    fireEvent.change(screen.getByLabelText("Ends"), { target: { value: end } });
    fireEvent.click(screen.getByRole("button", { name: "Save free delivery policy" }));
    await waitFor(() => expect(records[0].effective_to).toBe(new Date(end).toISOString()));
    expect(records).toHaveLength(1);
  }
});

it("retains Off when an ordinary background query refreshes before Save", async () => {
  const { client } = mount();
  fireEvent.click(await screen.findByText("Existing campaign"));
  fireEvent.click(screen.getByRole("button", { name: "Off", exact: true }));
  await client.invalidateQueries({ queryKey: ["settings", "freeDelivery"] });
  fireEvent.click(screen.getByRole("button", { name: "Save free delivery policy" }));
  await waitFor(() => expect(patchJson).toHaveBeenCalledWith("/settings/free-delivery-policy", expect.objectContaining({
    policy_id: original.id, is_enabled: false,
  })));
});

it("does not rewrite an unchanged campaign timeframe when switching Off", async () => {
  const effective_to = "2026-12-31T18:00:07.806095Z";
  mount({ effective_to });
  fireEvent.click(await screen.findByText("Existing campaign"));
  fireEvent.click(screen.getByRole("button", { name: "Off", exact: true }));
  fireEvent.click(screen.getByRole("button", { name: "Save free delivery policy" }));
  await waitFor(() => expect(patchJson).toHaveBeenCalledWith("/settings/free-delivery-policy", expect.objectContaining({
    policy_id: original.id, effective_from: original.effective_from, effective_to,
  })));
});

it("shows saved dates in the operator's local timezone", async () => {
  vi.stubEnv("TZ", "Africa/Lagos");
  mount();
  fireEvent.click(await screen.findByText("Existing campaign"));
  expect(screen.getByLabelText("Starts")).toHaveValue("2026-10-01T10:00");
});
