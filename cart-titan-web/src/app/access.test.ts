import { describe, expect, it } from "vitest";
import { firstAccessibleRoute, routes } from "./access";
import type { AuthUser } from "../shared/api/types";

const user = (permissions: string[], role_codes: string[] = []): AuthUser => ({
  id: "user-1",
  email: "ops@example.com",
  name: "Ops User",
  role_codes,
  permissions,
});

describe("Cart Titan route access manifest", () => {
  it("preserves existing URLs and adds the scoped follow-up view", () => {
    expect(routes.map((route) => route.path)).toEqual([
      "/",
      "/orders",
      "/logistics",
      "/productivity",
      "/finance-review",
      "/finance-review?tab=settlements",
      "/exports",
      "/customer-comms",
      "/settings",
      "/diagnostics",
      "/follow-ups",
    ]);
  });

  it("separates settings and diagnostics from normal queue access", () => {
    const queueUser = user(["queue.read"]);

    expect(routes.find((route) => route.path === "/orders")?.canAccess(queueUser)).toBe(true);
    expect(routes.find((route) => route.path === "/settings")?.canAccess(queueUser)).toBe(false);
    expect(routes.find((route) => route.path === "/diagnostics")?.canAccess(queueUser)).toBe(false);
  });

  it("keeps head ops as a settings-capable role", () => {
    expect(routes.find((route) => route.path === "/settings")?.canAccess(user([], ["head_ops"]))).toBe(true);
  });

  it("falls back to the first accessible nav route", () => {
    expect(firstAccessibleRoute(user(["provider.assign"])).path).toBe("/");
  });
});
