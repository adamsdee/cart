import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { FreeDeliveryPolicyDirectory } from "./FreeDeliveryPanel";
const meta = {
  store_options: [{ value: "uby", label: "UBY" }],
  channel_options: [{ value: "woocommerce", label: "WooCommerce" }],
};
const outside = {
  id: "outside",
  policy_name: "Outside November",
  store_code: "uby",
  channel_code: "woocommerce",
  destination_scope: "outside_lagos",
  discount_percent: "30.00",
  subtotal_basis: "after_discounts",
  end_exclusive: true,
  threshold_amount: "150000",
  is_enabled: true,
  effective_from: "2030-11-23T00:00:00+01:00",
  effective_to: "2030-12-01T00:00:00+01:00",
  lifecycle_status: "scheduled",
};
const lagos = {
  ...outside,
  id: "lagos",
  policy_name: "Lagos November",
  destination_scope: "lagos",
  discount_percent: "100.00",
  threshold_amount: "100000",
};
afterEach(cleanup);
function mount(
  rows = [outside, lagos],
  onSave = vi.fn().mockResolvedValue({}),
  canEdit = true,
) {
  render(
    <FreeDeliveryPolicyDirectory
      rows={rows}
      meta={meta}
      defaults={{ threshold_amount: "100000" }}
      search=""
      saving={false}
      canEdit={canEdit}
      onSearchChange={vi.fn()}
      onSave={onSave}
    />,
  );
  return onSave;
}
it("shows the independently scheduled regional offers and their different savings", () => {
  mount();
  fireEvent.click(screen.getByRole("button", { name: "Scheduled 2" }));
  expect(
    screen.getByText("Example: ₦12,000 delivery → ₦8,400"),
  ).toBeInTheDocument();
  expect(screen.getByText("Customer delivery fee: ₦0")).toBeInTheDocument();
  expect(
    screen.getByRole("button", { name: "Outside November" }),
  ).toBeInTheDocument();
  expect(
    screen.getByRole("button", { name: "Lagos November" }),
  ).toBeInTheDocument();
});
it("saves percentage, destination and Lagos-time dates on the same policy identity", async () => {
  const save = mount();
  fireEvent.click(screen.getByRole("button", { name: "Scheduled 2" }));
  fireEvent.click(screen.getByRole("button", { name: "Outside November" }));
  expect(screen.getByLabelText("Delivery discount (%)")).toHaveValue(30);
  expect(screen.getByLabelText("Delivery area")).toHaveValue("outside_lagos");
  fireEvent.change(screen.getByLabelText("Delivery discount (%)"), {
    target: { value: "25" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Save campaign" }));
  await waitFor(() =>
    expect(save).toHaveBeenCalledWith(
      expect.objectContaining({
        policy_id: "outside",
        destination_scope: "outside_lagos",
        discount_percent: "25",
        threshold_amount: "150000",
        effective_from: outside.effective_from,
        effective_to: outside.effective_to,
        end_exclusive: true,
        subtotal_basis: "after_discounts",
      }),
    ),
  );
});
it("blocks same-region overlap and allows the other region without retiring anything", () => {
  const save = mount([outside]);
  fireEvent.click(screen.getByRole("button", { name: "Add campaign" }));
  fireEvent.change(screen.getByLabelText("Campaign name"), {
    target: { value: "New offer" },
  });
  fireEvent.change(screen.getByLabelText("Delivery area"), {
    target: { value: "outside_lagos" },
  });
  fireEvent.change(screen.getByLabelText("Starts"), {
    target: { value: "2030-11-23T00:00" },
  });
  fireEvent.change(screen.getByLabelText("Ends"), {
    target: { value: "2030-12-01T00:00" },
  });
  fireEvent.click(screen.getByRole("button", { name: "On" }));
  expect(
    screen.getByText("An outside-Lagos offer overlaps these dates"),
  ).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Save campaign" })).toBeDisabled();
  fireEvent.change(screen.getByLabelText("Delivery area"), {
    target: { value: "lagos" },
  });
  expect(screen.getByRole("button", { name: "Save campaign" })).toBeEnabled();
  expect(save).not.toHaveBeenCalled();
});
it("validates percentages and hides that input for free delivery", () => {
  mount([]);
  fireEvent.click(screen.getByRole("button", { name: "Add campaign" }));
  fireEvent.change(screen.getByLabelText("Campaign name"), {
    target: { value: "New offer" },
  });
  fireEvent.click(
    screen.getByRole("button", { name: /Percentage off delivery/ }),
  );
  for (const invalid of ["0", "100", "101"]) {
    fireEvent.change(screen.getByLabelText("Delivery discount (%)"), {
      target: { value: invalid },
    });
    expect(
      screen.getByRole("button", { name: "Save campaign" }),
    ).toBeDisabled();
  }
  fireEvent.click(screen.getByRole("button", { name: /Free delivery/ }));
  expect(
    screen.queryByLabelText("Delivery discount (%)"),
  ).not.toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Save campaign" })).toBeEnabled();
});
it("retains the entered offer when server saving fails", async () => {
  const save = vi.fn().mockRejectedValue(new Error("Conflict"));
  mount([], save);
  fireEvent.click(screen.getByRole("button", { name: "Add campaign" }));
  fireEvent.change(screen.getByLabelText("Campaign name"), {
    target: { value: "Keep these entries" },
  });
  fireEvent.click(
    screen.getByRole("button", { name: /Percentage off delivery/ }),
  );
  fireEvent.click(screen.getByRole("button", { name: "Save campaign" }));
  await waitFor(() => expect(save).toHaveBeenCalled());
  expect(screen.getByRole("dialog")).toBeInTheDocument();
  expect(screen.getByLabelText("Campaign name")).toHaveValue(
    "Keep these entries",
  );
  expect(screen.getByLabelText("Delivery discount (%)")).toHaveValue(30);
});
it("preserves read-only access without exposing save actions", () => {
  mount([outside], vi.fn(), false);
  expect(
    screen.queryByRole("button", { name: "Add campaign" }),
  ).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Outside November" }));
  expect(screen.getByLabelText("Delivery area")).toBeDisabled();
  expect(
    screen.queryByRole("button", { name: "Save campaign" }),
  ).not.toBeInTheDocument();
});
