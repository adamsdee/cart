import { apiBlob } from "../api/client";

export type PackingSlipFormat = "letter" | "a4" | "thermal_4x6" | "thermal_roll";

type PrintableOrder = {
  id: string;
  external_order_ref?: string;
  blocked_reason?: string | null;
  print_block_reason?: string | null;
  current_status?: string | null;
  is_actionable?: boolean;
  payment_state?: string | null;
  fulfillment_method_code?: string | null;
  service_level_code?: string | null;
  delivery_area_code?: string | null;
  state_code?: string | null;
  coverage_code?: string | null;
  print_batch_ids?: string[];
  print_batch_count?: number;
};

const fulfillmentGroup = (value?: string | null) => {
  const normalized = String(value || "").toLowerCase();
  if (normalized.includes("pickup")) return "pickup";
  if (normalized.includes("delivery") || normalized.includes("shipping")) return "delivery";
  return normalized || "delivery";
};

const terminalStatuses = new Set(["completed", "delivered", "pickup_completed", "cancelled", "cancelled_complete", "refunded", "refunded_complete", "returned", "returned_complete", "closed"]);

export const getPrintBlockReason = (order?: PrintableOrder | null) => {
  if (!order) return "";
  if (order.print_block_reason !== undefined) return order.print_block_reason || "";
  if (order.blocked_reason) return String(order.blocked_reason);
  const status = String(order.current_status || "").toLowerCase();
  const printCount = order.print_batch_ids?.length || order.print_batch_count || 0;
  if (status === "finance_review") return "Only finance can complete the next step on this order.";
  if (status === "needs_resolution") return "This order is on hold. Check its blockers and order history before printing.";
  if (status === "delivery_exception") return "Resolve the delivery exception before printing.";
  if (terminalStatuses.has(status)) return "Closed orders cannot be printed.";
  if (order.is_actionable === false || (order.payment_state && order.payment_state !== "cleared")) {
    return "This order cannot move forward because payment is still on hold.";
  }
  if (status === "needs_printing") {
    const serviceLevel = String(order.service_level_code || "").toLowerCase();
    const deliveryLike = fulfillmentGroup(order.fulfillment_method_code) === "delivery";
    if (deliveryLike && !["pickup", "locker"].includes(serviceLevel) && (!order.delivery_area_code || !order.state_code || !order.coverage_code)) {
      return "Delivery area mapping required before printing.";
    }
    return "";
  }
  if (printCount > 0) return "";
  if (status === "ready") return "";
  if (status) return "Only Needs Printing orders can be printed before packing. Reprint is available after a slip already exists.";
  return "";
};

export const getPrintReadiness = (order?: PrintableOrder | null) => {
  const reason = getPrintBlockReason(order);
  const printCount = order?.print_batch_ids?.length || order?.print_batch_count || 0;
  if (reason) return { state: "blocked", label: "Not ready to print", reason };
  if (printCount > 0) return { state: "printed", label: `Printed ${printCount} time${printCount === 1 ? "" : "s"}`, reason: "" };
  if (order?.current_status === "needs_printing") return { state: "ready", label: "Ready to print", reason: "" };
  return { state: "neutral", label: "Print not needed", reason: "" };
};

export const openPackingSlipPdf = async (orderIds: string[], note: string, packingSlipFormat: PackingSlipFormat = "a4") => {
  const uniqueIds = [...new Set(orderIds.filter(Boolean))];
  if (!uniqueIds.length) throw new Error("Choose at least one order to print.");
  const blob = await apiBlob("/orders/packing-slips/pdf", {
    method: "POST",
    body: JSON.stringify({
      order_operation_ids: uniqueIds,
      note,
      record_print_batch: true,
      packing_slip_format: packingSlipFormat,
    }),
  });
  if (!blob) throw new Error("Packing slip download failed.");
  const url = URL.createObjectURL(blob);
  window.open(url, "_blank", "noopener,noreferrer");
  window.setTimeout(() => URL.revokeObjectURL(url), 60_000);
};
