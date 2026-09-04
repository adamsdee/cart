import { describe, expect, it } from "vitest";
import { detectWorkspaceSurface } from "./special-surfaces.js";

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
});
