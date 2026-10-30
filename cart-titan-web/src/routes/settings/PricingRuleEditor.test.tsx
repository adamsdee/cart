import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { PricingRuleEditor } from "./PricingRuleEditor";

afterEach(cleanup);
const detail = { id: "apo", area_label: "AP Filling Station, Apo", store_code: "uby", currency_code: "NGN", customer_charge_amount: "2500.00" };
it("saves an edited charge directly without submit or approve controls", () => {
  const onSave = vi.fn();
  render(<PricingRuleEditor detail={detail} loading={false} saving={false} onClose={vi.fn()} onSave={onSave} />);
  fireEvent.change(screen.getByLabelText("Customer charge (₦)"), { target: { value: "3500" } });
  fireEvent.click(screen.getByRole("button", { name: "Save price" }));
  expect(onSave).toHaveBeenCalledWith({ customer_charge_amount: "3500.00" });
  expect(screen.queryByRole("button", { name: /approve|submit|reject/i })).not.toBeInTheDocument();
});
it("prevents empty values and duplicate saves and displays failed saves", () => {
  const props = { detail, loading: false, saving: false, onClose: vi.fn(), onSave: vi.fn() };
  const { rerender } = render(<PricingRuleEditor {...props} />);
  fireEvent.change(screen.getByLabelText("Customer charge (₦)"), { target: { value: "" } });
  expect(screen.getByRole("button", { name: "Save price" })).toBeDisabled();
  rerender(<PricingRuleEditor {...props} saving error="Could not save price" />);
  expect(screen.getByRole("button", { name: "Saving…" })).toBeDisabled();
  expect(screen.getByRole("alert")).toHaveTextContent("Could not save price");
});
