import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { SettingsRecordEditor } from "./SettingsRecordEditor";

vi.mock("../../shared/auth/AuthContext", () => ({ useAuth: () => ({ user: { email: "owner@example.invalid", permissions: ["admin.settings"] } }) }));
afterEach(cleanup);

it("explains automatic partner approval and retains readiness without manual approval controls", () => {
  render(<QueryClientProvider client={new QueryClient()}><SettingsRecordEditor section="providers" isNew={false}
    loading={false} saving={false} canEdit detail={{ provider_code: "fez_interstate", provider_name: "Fez Interstate",
      provider_mode: "manual_update", approval_required: false, approval_status: "approved", missing_fields: ["contact_name"] }}
    onClose={vi.fn()} onSave={vi.fn()} onSubmit={vi.fn()} onApprove={vi.fn()} onReject={vi.fn()} />
  </QueryClientProvider>);
  expect(screen.getByText(/Partner approval is automatic when saved/)).toBeInTheDocument();
  expect(screen.getByText("Complete details for assignment")).toBeInTheDocument();
  expect(screen.queryByText("Save a draft, then finish setup")).not.toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Submit for approval" })).not.toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Approve partner" })).not.toBeInTheDocument();
  expect(screen.getByRole("button", { name: /Save/ })).toBeInTheDocument();
});

it("labels a future partner save according to the server policy", () => {
  render(<QueryClientProvider client={new QueryClient()}><SettingsRecordEditor section="providers" isNew
    loading={false} saving={false} canEdit meta={{ approval_required: false }}
    onClose={vi.fn()} onSave={vi.fn()} onSubmit={vi.fn()} onApprove={vi.fn()} onReject={vi.fn()} />
  </QueryClientProvider>);
  expect(screen.getByRole("button", { name: "Save partner" })).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Save draft" })).not.toBeInTheDocument();
});
