import type { AuthUser } from "../shared/api/types";

export type RouteKey =
  | "followUps"
  | "overview"
  | "orders"
  | "logistics"
  | "financeReview"
  | "settlementBatches"
  | "exports"
  | "productivity"
  | "customerComms"
  | "settings"
  | "diagnostics";

export type RouteDefinition = {
  key: RouteKey;
  label: string;
  path: string;
  nav: boolean;
  canAccess: (user: AuthUser) => boolean;
};

export const hasPermission = (user: AuthUser | null | undefined, permission: string) => Boolean(user?.permissions?.includes(permission));

export const isHeadOps = (user: AuthUser | null | undefined) => Boolean(user?.role_codes?.includes("head_ops"));

export const canFinanceLane = (user: AuthUser | null | undefined) =>
  ["payment_verification.review", "payment_status.read", "settlement_status.read", "payment_reference.read", "refund.initiate", "refund.approve"].some((permission) =>
    hasPermission(user, permission),
  );

export const canManageSettings = (user: AuthUser | null | undefined) => hasPermission(user, "staff.manage") || hasPermission(user, "admin.settings") || isHeadOps(user);

export const routes: RouteDefinition[] = [
  { key: "overview", label: "Overview", path: "/", nav: true, canAccess: () => true },
  { key: "orders", label: "Orders", path: "/orders", nav: true, canAccess: (user) => hasPermission(user, "queue.read") },
  {
    key: "logistics",
    label: "Logistics",
    path: "/logistics",
    nav: true,
    canAccess: (user) =>
      ["provider.assign", "provider_status.update", "handover.record", "proof.capture", "pickup.collection.record", "pickup.notification.send"].some((permission) =>
        hasPermission(user, permission),
      ),
  },
  { key: "productivity", label: "Productivity", path: "/productivity", nav: true, canAccess: (user) => hasPermission(user, "productivity.read") },
  { key: "financeReview", label: "Finance review", path: "/finance-review", nav: true, canAccess: (user) => canFinanceLane(user) },
  { key: "settlementBatches", label: "Settlement batches", path: "/finance-review?tab=settlements", nav: true, canAccess: (user) => canFinanceLane(user) && !user?.settlement_workspace_retired },
  { key: "exports", label: "Exports", path: "/exports", nav: true, canAccess: (user) => hasPermission(user, "queue.read") },
  {
    key: "customerComms",
    label: "Customer comms",
    path: "/customer-comms",
    nav: false,
    canAccess: (user) =>
      hasPermission(user, "queue.read") ||
      hasPermission(user, "provider.assign") ||
      hasPermission(user, "provider_status.update") ||
      canFinanceLane(user) ||
      hasPermission(user, "order.status.override"),
  },
  { key: "settings", label: "Settings", path: "/settings", nav: false, canAccess: (user) => canManageSettings(user) },
  { key: "diagnostics", label: "Diagnostics", path: "/diagnostics", nav: false, canAccess: (user) => hasPermission(user, "view_cart_titan_diagnostics") },
  { key: "followUps", label: "Follow-ups", path: "/follow-ups", nav: false, canAccess: (user) => hasPermission(user, "order.read") },
];

export const routeByPath = new Map(routes.map((route) => [route.path, route]));
export const routeByKey = new Map(routes.map((route) => [route.key, route]));

export const firstAccessibleRoute = (user: AuthUser) => routes.find((route) => route.nav && route.canAccess(user)) || routes[0];
