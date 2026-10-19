import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import type { OrderDetail } from "../../shared/api/types";
import { FezBookingStatus } from "./FezBookingStatus";

afterEach(cleanup);
const detail: OrderDetail = { id: "fixture", external_order_ref: "fixture", storefront_code: "woocommerce", channel_code: "ECOM", route_code: "abuja_fez_locker_pickup", current_status: "ready", payment_state: "cleared", customer_name_snapshot: "Fixture", currency_code: "NGN", order_total_amount: 1000, reconciliation_block_reasons: [], approved_zero_value_exception: false, is_actionable: true, lines: [], assignments: [], resolutions: [], payment_snapshots: [], print_batch_ids: [] };
it.each(["unknown", "succeeded"])("does not offer a duplicate request without a reference: %s", status => {
  render(<FezBookingStatus detail={{ ...detail, provider_order_submissions: [{ provider_code: "fez", submission_status: status }] }} refresh={() => {}} submit={() => {}} busy={false} />);
  expect(screen.getByText("FEZ booking outcome unknown")).toBeInTheDocument();
  expect(screen.queryByText("Request FEZ booking")).not.toBeInTheDocument();
});
it("shows a booking reference without pretending collection occurred", () => {
  render(<FezBookingStatus detail={{ ...detail, provider_order_submissions: [{ provider_code: "fez", submission_status: "succeeded", provider_reference: "FEZ-FIXTURE" }] }} refresh={() => {}} busy={false} />);
  expect(screen.getByText("FEZ booking confirmed")).toBeInTheDocument();
  expect(screen.getByText(/FEZ-FIXTURE.*does not mean/)).toBeInTheDocument();
});
it("refreshes saved pending work without resending it", () => {
  const refresh = vi.fn();
  render(<FezBookingStatus detail={{ ...detail, provider_order_submissions: [{ provider_code: "fez", submission_status: "pending" }] }} refresh={refresh} submit={() => {}} busy={false} />);
  expect(screen.getByText("FEZ booking pending")).toBeInTheDocument();
  fireEvent.click(screen.getByText("Refresh booking status"));
  expect(refresh).toHaveBeenCalledOnce();
  expect(screen.queryByText("Request FEZ booking")).not.toBeInTheDocument();
});
it("keeps held orders blocked and hides FEZ controls on other routes", () => {
  const { rerender } = render(<FezBookingStatus detail={{ ...detail, is_actionable: false }} refresh={() => {}} submit={() => {}} busy={false} />);
  expect(screen.getByText("FEZ booking blocked by order hold")).toBeInTheDocument();
  expect(screen.queryByText("Request FEZ booking")).not.toBeInTheDocument();
  rerender(<FezBookingStatus detail={{ ...detail, route_code: "standard_delivery" }} refresh={() => {}} busy={false} />);
  expect(screen.queryByLabelText("FEZ booking")).not.toBeInTheDocument();
});
