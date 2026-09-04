import { describe, expect, it } from "vitest";
import {
  buildPickupCollectionNote,
  detectWorkspaceSurface,
  parsePickupCollectionNote,
  renderPickupSurface,
} from "./special-surfaces.js";

describe("special workspace surface detection", () => {
  it("routes staging provider and pickup paths before the main app router", () => {
    expect(detectWorkspaceSurface("orders-staging.buybetter.ng", "/provider")).toBe("provider");
    expect(detectWorkspaceSurface("orders-staging.buybetter.ng", "/provider/orders")).toBe("provider");
    expect(detectWorkspaceSurface("orders-staging.buybetter.ng", "/pickup")).toBe("pickup");
    expect(detectWorkspaceSurface("orders-staging.buybetter.ng", "/pickup/orders")).toBe("pickup");
  });

  it("does not treat the staging root as a special surface", () => {
    expect(detectWorkspaceSurface("orders-staging.buybetter.ng", "/")).toBeNull();
  });

  it("builds a pickup collection note with recipient and legal confirmation", () => {
    expect(
      buildPickupCollectionNote({
        pickupName: " Abby Olanike ",
        releasedBy: " Cart Titan Admin ",
        note: "ID checked",
      }),
    ).toBe(
      "Picked up by Abby Olanike · Released by Cart Titan Admin · Pickup confirmation accepted by recipient · ID checked",
    );
  });

  it("parses pickup collection proof from the stored note", () => {
    expect(
      parsePickupCollectionNote(
        "Picked up by Abby Olanike · Released by Cart Titan Admin · Pickup confirmation accepted by recipient · ID checked",
      ),
    ).toEqual({
      pickedUpBy: "Abby Olanike",
      releasedBy: "Cart Titan Admin",
      accepted: true,
      note: "ID checked",
    });
  });

  it("locks already collected pickup lookups instead of showing the editable confirmation form", () => {
    const html = renderPickupSurface({
      user: { name: "BuyBetter Cart Titan Staging Admin" },
      search: "504812",
      pickupName: "",
      legalAccepted: false,
      note: "",
      error: "",
      toast: "",
      lookup: {
        id: "order-1",
        external_order_ref: "504812",
        customer_name: "Abby Olanike",
        pickup_location_label: "Lekki store",
        item_count: 1,
        current_status: "pickup_completed",
        pickup_completed_at: "2026-09-04T08:14:22Z",
        pickup_completed_by: "ops@example.com",
        pickup_completion_note:
          "Picked up by Abby Olanike · Released by BuyBetter Cart Titan Staging Admin · Pickup confirmation accepted by recipient · ID checked",
      },
    });

    expect(html).toContain("Already picked up");
    expect(html).toContain("Abby Olanike");
    expect(html).toContain("Picked up at");
    expect(html).toContain("Accepted by recipient");
    expect(html).not.toContain("data-pickup-confirm");
    expect(html).not.toContain("data-pickup-legal");
  });
});
