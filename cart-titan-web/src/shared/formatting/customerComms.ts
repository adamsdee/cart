import type { CustomerComms } from "../api/types";
import { titleCase } from "./format";

export const customerMessageLabel = (item: CustomerComms["items"][number]) =>
  item.delivery_status_label || (item.status === "sent" ? "Accepted by mail provider" : titleCase(item.status));

export const customerMessageStatus = (item: CustomerComms["items"][number]) =>
  item.delivery_status || (item.status === "sent" ? "accepted" : item.status);
