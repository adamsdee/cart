import { titleCase } from "../../shared/formatting/format";

const fieldLabels: Record<string, string> = {
  route_code: "Delivery route",
  pickup_location_code: "Pickup location",
  pickup_location_label: "Pickup location",
  delivery_address_line_1: "Address line 1",
  delivery_address_line_2: "Address line 2",
  delivery_city: "City",
  delivery_state: "State",
  delivery_postcode: "Postcode",
  delivery_country: "Country",
  service_level_code: "Delivery service",
  delivery_area_code: "Delivery area",
  coverage_code: "Delivery coverage",
  state_code: "Delivery state code",
};

const isRecord = (value: unknown): value is Record<string, unknown> =>
  value !== null && typeof value === "object" && !Array.isArray(value);

const displayValue = (field: string, value: unknown) => {
  if (value === undefined) return "Not recorded";
  if (value === null || value === "") return "None";
  return field.endsWith("_code") ? titleCase(value) : String(value);
};

export const FulfillmentCorrectionNote = ({ note }: { note: string }) => {
  let correction: unknown;
  try { correction = JSON.parse(note); } catch { /* Preserve older plain-text notes. */ }
  if (!isRecord(correction) || correction.reason !== "confirmed_checkout_delivery" ||
      !isRecord(correction.before) || !isRecord(correction.after)) {
    return <p className="audit-note">{note}</p>;
  }
  const { before, after } = correction;
  const changes = Object.keys(after).filter(field => before[field] !== after[field] &&
    !(field === "pickup_location_code" && "pickup_location_label" in after));
  return <div className="audit-note">
    <p>Corrected to match the delivery option selected at checkout.</p>
    <ul>{changes.map(field => <li key={field}>
      {fieldLabels[field] || titleCase(field)}: {displayValue(field, before[field])} → {displayValue(field, after[field])}
    </li>)}</ul>
  </div>;
};
