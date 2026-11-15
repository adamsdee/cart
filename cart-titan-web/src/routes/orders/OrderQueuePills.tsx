type PillTone = "neutral" | "green" | "blue" | "amber" | "red" | "violet" | "indigo" | "cyan" | "orange" | "teal" | "fuchsia";

const statusTones: Record<string, PillTone> = {
  needs_printing: "blue",
  ready_to_pack: "violet",
  picked: "violet",
  ready: "green",
  in_progress: "blue",
  delivered: "green",
  pickup_completed: "green",
  cancelled_complete: "red",
  delivery_exception: "amber",
  returned: "amber",
  returned_complete: "amber",
  needs_reconciliation: "amber",
  needs_resolution: "amber",
  finance_review: "amber",
  closed: "amber",
  refunded_complete: "amber",
};

const QueuePill = ({ label, tone }: { label: string; tone: PillTone }) => (
  <span className={`status-chip ct-queue-pill ct-queue-pill-${tone}`}>{label}</span>
);

export const OrderStatusPill = ({ status, label }: { status: string; label: string }) => (
  <QueuePill label={label} tone={statusTones[status] || "neutral"} />
);

// Colour the existing API display label; never reinterpret or change its route.
// This also gives an identical visible label the same colour on either queue.
const fulfillmentTone = (label: string): PillTone => {
  const value = label.toLowerCase();
  if (value.includes("locker")) return "fuchsia";
  if (value.includes("surulere")) return "violet";
  if (value.includes("lekki")) return "indigo";
  if (value.includes("interstate")) return "orange";
  if (value.includes("mainland")) return "cyan";
  if (value.includes("island")) return "teal";
  if (value.includes("pickup")) return "violet";
  if (value.includes("delivery")) return "blue";
  return "neutral";
};

export const FulfillmentPill = ({ label }: { label: string }) => (
  <QueuePill label={label} tone={fulfillmentTone(label)} />
);

const partnerTones: Record<string, PillTone> = {
  abc: "cyan",
  fez_interstate: "indigo",
  fez: "blue",
};

export const LogisticsPartnerPill = ({ label, code }: { label: string; code?: string | null }) => (
  <QueuePill label={label} tone={code ? partnerTones[code] || "neutral" : "neutral"} />
);
