import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { LoginPage } from "./AppShell";
import { api } from "../shared/api/client";

vi.mock("../shared/auth/AuthContext", () => ({ useAuth: () => ({ login: vi.fn(), loading: false, error: null }) }));
vi.mock("../shared/api/client", () => ({ api: vi.fn(), API_BASE_URL: "/api" }));

afterEach(() => { cleanup(); vi.clearAllMocks(); window.history.replaceState({}, "", "/"); });
const showLogin = () => render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><LoginPage /></QueryClientProvider>);

describe("Zoho pilot login", () => {
  it("offers the server login URL when Zoho is configured", async () => {
    vi.mocked(api).mockResolvedValue({ zoho_enabled: true });
    showLogin();
    expect(await screen.findByRole("link", { name: "Sign in with Zoho" })).toHaveAttribute("href", "/api/auth/zoho/login");
    expect(screen.getByLabelText("Password")).toBeInTheDocument();
  });
  it("keeps login usable while Zoho is disabled", async () => {
    vi.mocked(api).mockResolvedValue({ zoho_enabled: false });
    showLogin();
    expect(await screen.findByRole("button", { name: "Sign in" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Sign in with Zoho" })).not.toBeInTheDocument();
  });
  it("explains a failed callback without echoing callback content", async () => {
    vi.mocked(api).mockResolvedValue({ zoho_enabled: true });
    window.history.replaceState({}, "", "/?auth_error=zoho_sign_in_failed&error_description=secret-text");
    showLogin();
    expect(await screen.findByRole("alert")).toHaveTextContent("Try again with your assigned company account");
    expect(screen.queryByText("secret-text")).not.toBeInTheDocument();
  });
});
