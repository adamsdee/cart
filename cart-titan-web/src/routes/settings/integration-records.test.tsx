import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api, patchJson, postJson } from "../../shared/api/client";
import { SettingsPage } from "./SettingsPage";

vi.mock("../../shared/auth/AuthContext", () => ({
  useAuth: () => ({ user: { id: "ops", role_codes: ["head_ops"], permissions: ["admin.settings"] } }),
}));
vi.mock("../../shared/api/client", () => ({ api: vi.fn(), patchJson: vi.fn(), postJson: vi.fn() }));

const connection = {
  id: "connection-1",
  connection_name: "FEZ connection record",
  connection_code: "fez",
  store_code: "uby",
  purpose_label: "Locker bookings",
  status_code: "connected",
  integration_enabled: true,
  backend_secret_configured: true,
  last_checked_at: null,
};

beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(api).mockImplementation(async (path) => {
    if (path === "/settings/integrations") return { items: [connection] };
    if (path === "/settings/integrations/connection-1") return connection;
    if (path.endsWith("/meta")) return {};
    return { items: [] };
  });
  vi.mocked(postJson).mockResolvedValue(connection);
});
afterEach(cleanup);

async function openIntegrations() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(<QueryClientProvider client={client}><SettingsPage /></QueryClientProvider>);
  fireEvent.click(screen.getByRole("button", { name: /^Integrations/ }));
  await screen.findByText(connection.connection_name);
}

describe("integration directory records", () => {
  it("distinguishes recorded status from a live check without changing provider configuration", async () => {
    await openIntegrations();
    expect(screen.getByRole("heading", { name: "Connection records" })).toBeInTheDocument();
    expect(screen.getByRole("columnheader", { name: "Recorded status" })).toBeInTheDocument();
    expect(screen.getByRole("columnheader", { name: "Recorded check time" })).toBeInTheDocument();
    expect(screen.getByText("No check recorded")).toBeInTheDocument();
    expect(screen.getByText(/Saving or approving a record does not enable or disable an integration/)).toBeInTheDocument();
    fireEvent.click(screen.getByText(connection.connection_name));
    await screen.findByRole("button", { name: "Approve record" });
    expect(screen.getByText(/does not test the connection, change credentials, or control live provider activity/)).toBeInTheDocument();
    expect(postJson).not.toHaveBeenCalled();
    expect(patchJson).not.toHaveBeenCalled();
    expect(vi.mocked(api).mock.calls.every(([, options]) => !options?.method || options.method === "GET")).toBe(true);
  });

  it("keeps record approval on its existing endpoint and sends no provider mutation", async () => {
    await openIntegrations();
    fireEvent.click(screen.getByText(connection.connection_name));
    fireEvent.click(await screen.findByRole("button", { name: "Approve record" }));
    await waitFor(() => expect(postJson).toHaveBeenCalledExactlyOnceWith("/settings/integrations/connection-1/approve"));
    expect(patchJson).not.toHaveBeenCalled();
  });
});
