// One colour meaning for partner pills and assignment-picker identities.
export const logisticsPartnerTone = (code?: string | null): "cyan" | "indigo" | "blue" | "neutral" => {
  if (code === "abc") return "cyan";
  if (code === "fez_interstate") return "indigo";
  if (code === "fez") return "blue";
  return "neutral";
};
