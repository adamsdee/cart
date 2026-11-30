import { api } from "../api/client";
import type { OrderDetail } from "../api/types";

// Load the current assignment and destination immediately before printing.
export async function printManifest(ids: string[]) {
  const unique = [...new Set(ids)];
  if (!unique.length || unique.length > 250) throw new Error("Select between 1 and 250 orders.");
  const preview = window.open("", "_blank");
  if (!preview) throw new Error("Allow pop-ups to print the manifest.");
  try {
    const orders = await Promise.all(unique.map(id => api<OrderDetail>(`/orders/${id}`)));
    if (orders.some(order => !order.assignments?.length)) throw new Error("Every selected order must have an assigned logistics partner.");
    const doc = preview.document;
    doc.title = "Logistics manifest";
    const title = doc.createElement("h1"); title.textContent = "Logistics manifest"; doc.body.append(title);
    const table = doc.createElement("table"); table.style.cssText = "border-collapse:collapse;width:100%;font:14px sans-serif";
    const head = table.createTHead().insertRow();
    for (const label of ["Order number", "Shipping location", "Customer name"]) { const cell = doc.createElement("th"); cell.textContent = label; cell.style.cssText = "border:1px solid #333;padding:8px;text-align:left"; head.append(cell); }
    const body = table.createTBody();
    for (const order of orders) {
      const row = body.insertRow();
      const location = order.delivery_address_label || [order.delivery_address_line_1, order.delivery_address_line_2, order.delivery_city, order.delivery_state].filter(Boolean).join(", ") || order.destination_label || order.delivery_area_label || "Not recorded";
      for (const value of [order.external_order_ref, location, order.customer_name_snapshot]) { const cell = row.insertCell(); cell.textContent = value; cell.style.cssText = "border:1px solid #333;padding:8px"; }
    }
    doc.body.append(table); preview.focus(); preview.print();
  } catch (error) { preview.close(); throw error; }
}
