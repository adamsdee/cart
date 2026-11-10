import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { SettingsRecordEditor } from "./SettingsRecordEditor";
import { FreeDeliveryPolicyDirectory } from "./FreeDeliveryPanel";
import { validateGeography } from "./CoveragePanel";
import { dateInput, datePayload } from "./SettingsUI";
import { api } from "../../shared/api/client";
vi.mock("../../shared/auth/AuthContext", () => ({
  useAuth: () => ({
    user: {
      id: "owner",
      email: "owner@example.invalid",
      permissions: ["admin.settings", "staff.owner"],
    },
  }),
}));
vi.mock("../../shared/api/client", () => ({ api: vi.fn() }));
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});
beforeEach(() => {
  vi.mocked(api).mockResolvedValue({
    store_options: ["uby"],
    state_options: [
      {
        state_code: "LA",
        state_name: "Lagos",
        geopolitical_zone_code: "south_west",
      },
    ],
  });
});
const props = {
  section: "providers" as const,
  isNew: true,
  loading: false,
  saving: false,
  canEdit: true,
  onClose: vi.fn(),
  onSave: vi.fn(),
  onSubmit: vi.fn(),
  onApprove: vi.fn(),
  onReject: vi.fn(),
};
const providerMeta = {
  provider_mode_options: [{ value: "manual_update", label: "Manual update" }],
  service_code_options: [{ value: "standard", label: "Standard" }],
  coverage_code_options: [{ value: "lagos_island", label: "Lagos Island" }],
  fulfillment_method_options: [
    { value: "provider_delivery", label: "Provider delivery" },
  ],
};
const wrap = (node: React.ReactNode) =>
  render(
    <QueryClientProvider
      client={
        new QueryClient({ defaultOptions: { queries: { retry: false } } })
      }
    >
      {node}
    </QueryClientProvider>,
  );
it("retains typed partner data through refreshed detail props and creates only a draft payload", () => {
  const save = vi.fn();
  const { rerender } = wrap(
    <SettingsRecordEditor {...props} meta={providerMeta} onSave={save} />,
  );
  fireEvent.change(screen.getByLabelText("Partner name"), {
    target: { value: "Example courier" },
  });
  fireEvent.change(screen.getByLabelText("Contact name"), {
    target: { value: "Example contact" },
  });
  fireEvent.click(screen.getByLabelText("Standard"));
  const client = new QueryClient();
  rerender(
    <QueryClientProvider client={client}>
      <SettingsRecordEditor
        {...props}
        detail={{}}
        meta={providerMeta}
        onSave={save}
      />
    </QueryClientProvider>,
  );
  expect(screen.getByLabelText("Partner name")).toHaveValue("Example courier");
  fireEvent.click(screen.getByRole("button", { name: "Save draft" }));
  expect(save).toHaveBeenCalledExactlyOnceWith(
    expect.objectContaining({
      provider_name: "Example courier",
      provider_mode: "manual_update",
      service_codes: ["standard"],
    }),
  );
  expect(
    screen.queryByRole("button", { name: /Approve partner/ }),
  ).not.toBeInTheDocument();
  expect(save.mock.calls[0][0]).not.toHaveProperty("integration_enabled");
});
it("keeps failed partner saves editable and prevents duplicate saves while pending", () => {
  const client = new QueryClient();
  const save = vi.fn();
  const { rerender } = render(
    <QueryClientProvider client={client}>
      <SettingsRecordEditor {...props} meta={providerMeta} onSave={save} />
    </QueryClientProvider>,
  );
  fireEvent.change(screen.getByLabelText("Partner name"), {
    target: { value: "Retained draft" },
  });
  rerender(
    <QueryClientProvider client={client}>
      <SettingsRecordEditor
        {...props}
        meta={providerMeta}
        error="Request failed; check before retrying"
        onSave={save}
        saving
      />
    </QueryClientProvider>,
  );
  expect(screen.getByLabelText("Partner name")).toHaveValue("Retained draft");
  expect(screen.getByRole("alert")).toHaveTextContent("Request failed");
  fireEvent.click(screen.getByRole("button", { name: "Saving…" }));
  expect(save).not.toHaveBeenCalled();
});
it("creates a state fallback using metadata and always keeps the unresolved guard", async () => {
  const save = vi.fn();
  wrap(
    <SettingsRecordEditor
      {...props}
      section="fallbackRules"
      meta={{
        scope_type_options: [
          { value: "state", label: "State" },
          { value: "zone", label: "Zone" },
        ],
        service_level_options: [{ value: "standard", label: "Standard" }],
      }}
      onSave={save}
    />,
  );
  await screen.findByRole("option", { name: "UBY" });
  fireEvent.change(screen.getByLabelText("Store"), {
    target: { value: "uby" },
  });
  fireEvent.change(screen.getByLabelText("State"), { target: { value: "LA" } });
  fireEvent.change(screen.getByLabelText("Customer charge (₦)"), {
    target: { value: "4500" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Save changes" }));
  expect(save).toHaveBeenCalledExactlyOnceWith(
    expect.objectContaining({
      store_code: "uby",
      scope_type: "state",
      state_code: "LA",
      geopolitical_zone_code: null,
      fulfillment_method_code: "delivery",
      service_level_code: "standard",
      customer_charge_amount: "4500.00",
      requires_unresolved_area: true,
    }),
  );
  expect(
    screen.queryByRole("button", { name: /approve|submit/i }),
  ).not.toBeInTheDocument();
});
it("edits a delivery rule without resubmitting immutable area identity or effective dates", () => {
  const save = vi.fn();
  wrap(
    <SettingsRecordEditor
      {...props}
      section="deliveryRules"
      isNew={false}
      detail={{
        id: "rule",
        store_code: "uby",
        delivery_area_code: "agungi",
        customer_charge_amount: "3000",
        is_allowed: true,
        priority: 100,
        effective_from: "2026-01-01T00:00:00Z",
      }}
      onSave={save}
    />,
  );
  fireEvent.change(screen.getByLabelText("Customer charge (₦)"), {
    target: { value: "3500" },
  });
  fireEvent.change(screen.getByLabelText("Availability"), {
    target: { value: "false" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Save changes" }));
  expect(save).toHaveBeenCalledExactlyOnceWith({
    customer_charge_amount: "3500.00",
    source_note: null,
    is_allowed: false,
    priority: 100,
  });
});
it("preserves numeric weekdays and rejects removing every day", () => {
  const save = vi.fn();
  wrap(
    <SettingsRecordEditor
      {...props}
      section="sameDayPolicies"
      isNew={false}
      detail={{
        id: "cutoff",
        weekday_numbers: [1],
        cutoff_time_local: "11:00",
        timezone_name: "Africa/Lagos",
      }}
      meta={{ weekday_options: [{ value: 1, label: "Monday" }] }}
      onSave={save}
    />,
  );
  fireEvent.click(screen.getByRole("button", { name: "Save changes" }));
  expect(save).toHaveBeenCalledWith({
    weekday_numbers: [1],
    cutoff_time_local: "11:00",
    source_note: null,
  });
  save.mockClear();
  fireEvent.click(screen.getByLabelText("Monday"));
  fireEvent.click(screen.getByRole("button", { name: "Save changes" }));
  expect(save).not.toHaveBeenCalled();
  expect(screen.getByRole("alert")).toHaveTextContent("at least one");
});
it("creates an integration record with a generated code and the selected purpose label", () => {
  const save = vi.fn();
  wrap(
    <SettingsRecordEditor
      {...props}
      section="integrations"
      onSave={save}
      meta={{
        store_options: [{ value: "uby", label: "UBY" }],
        purpose_options: [
          { value: "checkout_quote", label: "Checkout quotes" },
        ],
        update_method_options: [{ value: "plugin_api", label: "Plugin API" }],
        status_options: [{ value: "draft", label: "Draft" }],
      }}
    />,
  );
  fireEvent.change(screen.getByLabelText("Connection name"), {
    target: { value: "Example checkout" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Save draft" }));
  expect(save).toHaveBeenCalledExactlyOnceWith(
    expect.objectContaining({
      connection_code: "example_checkout",
      connection_name: "Example checkout",
      purpose_code: "checkout_quote",
      purpose_label: "Checkout quotes",
      backend_secret_configured: false,
      integration_enabled: false,
    }),
  );
  expect(
    screen.queryByRole("button", { name: "Approve record" }),
  ).not.toBeInTheDocument();
});
it("blocks maker approval and unsaved record review", () => {
  const approve = vi.fn();
  wrap(
    <SettingsRecordEditor
      {...props}
      section="integrations"
      isNew={false}
      detail={{
        approval_status: "pending_approval",
        submitted_for_approval_by: "owner@example.invalid",
        availability: { can_approve: true },
        connection_name: "Example",
      }}
      onApprove={approve}
    />,
  );
  expect(screen.getByRole("button", { name: "Approve record" })).toBeDisabled();
  fireEvent.click(screen.getByRole("button", { name: "Approve record" }));
  expect(approve).not.toHaveBeenCalled();
});
it("does not show write actions to a provider approval-only reader", () => {
  wrap(
    <SettingsRecordEditor
      {...props}
      isNew={false}
      canEdit={false}
      detail={{
        provider_code: "abc",
        provider_name: "ABC",
        approval_status: "pending_approval",
        missing_fields: [],
      }}
    />,
  );
  expect(screen.getByLabelText("Partner name")).toBeDisabled();
  expect(
    screen.queryByRole("button", { name: "Save draft" }),
  ).not.toBeInTheDocument();
  expect(
    screen.queryByRole("button", { name: "Upload contract" }),
  ).not.toBeInTheDocument();
});
it("validates reference geography before enabling any import", () => {
  expect(validateGeography("bad").payload).toBeUndefined();
  expect(validateGeography('{"states":[],"lgas":[]}').payload).toBeUndefined();
  expect(validateGeography('{"states":[{}],"lgas":[]}').error).toMatch(
    /missing/,
  );
  expect(
    validateGeography(
      '{"states":[{"state_code":"LA","state_name":"Lagos"}],"lgas":[]}',
    ),
  ).toMatchObject({
    states: 1,
    lgas: 0,
    payload: { states: expect.any(Array) },
  });
});
it("uses Lagos time regardless of host timezone and preserves untouched date precision", () => {
  const original = "2026-12-01T06:48:07.806095Z";
  expect(dateInput(original)).toBe("2026-12-01T07:48");
  expect(datePayload("2026-12-01T07:48", original)).toBe(original);
  expect(datePayload("2026-12-02T07:48", original)).toBe(
    "2026-12-02T06:48:00.000Z",
  );
});
it("retains a campaign and its original policy ID until an async save succeeds", async () => {
  let resolve: (v: unknown) => void = () => {};
  const save = vi.fn(
    () =>
      new Promise((r) => {
        resolve = r;
      }),
  );
  wrap(
    <FreeDeliveryPolicyDirectory
      rows={[
        {
          id: "existing",
          policy_name: "Current campaign",
          store_code: "uby",
          channel_code: "woocommerce",
          is_enabled: true,
          threshold_amount: "100000",
          lifecycle_status: "active",
        },
      ]}
      meta={{ store_options: ["uby"], channel_options: ["woocommerce"] }}
      search=""
      saving={false}
      canEdit
      onSearchChange={vi.fn()}
      onSave={save}
    />,
  );
  fireEvent.click(screen.getByRole("button", { name: "Current campaign" }));
  fireEvent.click(screen.getByRole("button", { name: "Off" }));
  fireEvent.click(
    screen.getByRole("button", { name: "Save free delivery policy" }),
  );
  expect(screen.getByRole("dialog")).toBeInTheDocument();
  expect(save).toHaveBeenCalledWith(
    expect.objectContaining({ policy_id: "existing", is_enabled: false }),
  );
  resolve({});
  await waitFor(() =>
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument(),
  );
});

it("makes the actual application mount inert during a modal and restores it on close", () => {
  const app = document.createElement("div");
  app.id = "app";
  document.body.append(app);
  const { unmount } = wrap(
    <SettingsRecordEditor {...props} meta={providerMeta} />,
  );
  expect(app.inert).toBe(true);
  expect(document.body.style.overflow).toBe("hidden");
  unmount();
  expect(app.inert).toBe(false);
  expect(document.body.style.overflow).not.toBe("hidden");
  app.remove();
});

it("sends explicit empty values when clearing optional integration details", () => {
  const save = vi.fn();
  wrap(
    <SettingsRecordEditor
      {...props}
      section="integrations"
      isNew={false}
      detail={{
        connection_name: "Example",
        purpose_label: "Quotes",
        notes: "Old note",
        provider_code: "abc",
        last_checked_at: "2026-11-10T07:00:00Z",
      }}
      meta={{
        store_options: [{ value: "uby", label: "UBY" }],
        purpose_options: [{ value: "checkout_quote", label: "Quotes" }],
        update_method_options: [{ value: "plugin_api", label: "Plugin API" }],
        status_options: [{ value: "draft", label: "Draft" }],
      }}
      onSave={save}
    />,
  );
  fireEvent.change(screen.getByLabelText("Change note (optional)"), {
    target: { value: "" },
  });
  fireEvent.change(screen.getByLabelText("Delivery partner (optional)"), {
    target: { value: "" },
  });
  fireEvent.change(
    screen.getByLabelText("Recorded check time (ISO timestamp, optional)"),
    { target: { value: "" } },
  );
  fireEvent.click(screen.getByRole("button", { name: "Save record" }));
  expect(save).toHaveBeenCalledWith(
    expect.objectContaining({
      notes: "",
      provider_code: "",
      last_checked_at: "",
    }),
  );
});

it("keeps inactive partner status explicit and preserves it when saving details", () => {
  const save = vi.fn();
  wrap(
    <SettingsRecordEditor
      {...props}
      isNew={false}
      detail={{
        provider_name: "Inactive example",
        provider_mode: "manual_update",
        is_active: false,
        approval_status: "approved",
        missing_fields: [],
      }}
      meta={providerMeta}
      onSave={save}
    />,
  );
  expect(screen.getByText(/This partner is inactive/)).toBeInTheDocument();
  expect(screen.getByLabelText(/Partner active/)).not.toBeChecked();
  fireEvent.click(screen.getByRole("button", { name: "Save draft" }));
  expect(save).toHaveBeenCalledWith(
    expect.objectContaining({ is_active: false }),
  );
});
