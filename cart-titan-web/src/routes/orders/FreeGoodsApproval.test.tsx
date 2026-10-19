import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import type { OrderDetail } from "../../shared/api/types";
import { FreeGoodsApproval } from "./FreeGoodsApproval";

afterEach(cleanup);
const detail: OrderDetail = { id: "fixture", external_order_ref: "fixture", storefront_code: "woocommerce", channel_code: "ECOM", route_code: "abuja_fez_locker_pickup", current_status: "needs_reconciliation", payment_state: "cleared", customer_name_snapshot: "Fixture", currency_code: "NGN", order_total_amount: "2637.50", source_charge_breakdown: { shipping: "2500.00", fees: "137.50", tax: "0.00" }, reconciliation_block_reasons: ["missing_positive_line_total"], approved_zero_value_exception: false, is_actionable: false, lines: [{ id: "gift", sku: "GIFT", product_name_snapshot: "Free fixture", quantity_ordered: 1, line_total_amount: 0 }], assignments: [], resolutions: [], payment_snapshots: [], print_batch_ids: [] };

it("submits an explicit reason and note without changing prices", () => {
  const approve = vi.fn();
  render(<FreeGoodsApproval detail={detail} canApprove busy={false} approve={approve} />);
  fireEvent.change(screen.getByLabelText("Reason"), { target: { value: "goodwill" } });
  fireEvent.change(screen.getByLabelText("Review note"), { target: { value: "Reviewed promotion" } });
  fireEvent.click(screen.getByText("Approve free merchandise"));
  expect(approve).toHaveBeenCalledWith("goodwill", "Reviewed promotion");
  expect(detail.order_total_amount).toBe("2637.50");
});
it.each([
  { payment_state: "pending" }, { source_charge_breakdown: null },
  { source_charge_breakdown: { shipping: "2500", fees: "0", tax: "0" } },
  { current_status: "finance_review" },
])("does not offer approval for unpaid, incomplete or held orders: %j", change => {
  render(<FreeGoodsApproval detail={{ ...detail, ...change }} canApprove busy={false} approve={() => {}} />);
  expect(screen.queryByText("Approve free merchandise")).not.toBeInTheDocument();
});
it("respects the existing permission and shows an approved decision", () => {
  const { rerender } = render(<FreeGoodsApproval detail={detail} canApprove={false} busy={false} approve={() => {}} />);
  expect(screen.queryByText("Approve free merchandise")).not.toBeInTheDocument();
  expect(screen.getByText(/authorised Ops or Finance/)).toBeInTheDocument();
  rerender(<FreeGoodsApproval detail={{ ...detail, approved_zero_value_exception: true }} canApprove busy={false} approve={() => {}} />);
  expect(screen.getByText(/Normal packing and QC/)).toBeInTheDocument();
});
