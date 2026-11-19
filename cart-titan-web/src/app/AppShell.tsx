import { useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Outlet, useLocation, useMatch, useNavigate } from "react-router-dom";
import {
  Activity,
  BarChart3,
  Bell,
  Boxes,
  ChevronDown,
  Download,
  FileSearch,
  Home,
  MessageSquareText,
  ReceiptText,
  Search,
  Settings,
  ShieldCheck,
  Sidebar,
  Truck,
} from "lucide-react";
import { canFinanceLane, firstAccessibleRoute, routes } from "./access";
import { useAuth } from "../shared/auth/AuthContext";
import { BlockedState, LoadingState } from "../shared/ui/StateViews";
import { api, API_BASE_URL } from "../shared/api/client";
import type { OverviewResponse } from "../shared/api/types";

type SidebarState = "expanded" | "icon";

const routeIcons = {
  followUps: Truck,
  overview: Home,
  orders: Boxes,
  logistics: Truck,
  financeReview: ShieldCheck,
  settlementBatches: ReceiptText,
  exports: Download,
  productivity: BarChart3,
  customerComms: MessageSquareText,
  settings: Settings,
  diagnostics: FileSearch,
};

const routeSections = {
  main: ["overview", "orders", "logistics", "productivity"],
  admin: ["financeReview", "settlementBatches", "exports", "settings", "diagnostics"],
} as const;

const routeUrl = (path: string) => new URL(path, "http://cart-titan.local");

const routeMatchesLocation = (routePath: string, pathname: string, search: string) => {
  const url = routeUrl(routePath);
  if (url.pathname !== pathname) return false;
  if (url.search) return url.search === search;
  return search === "";
};

const breadcrumbsForPath = (pathname: string, businessName: string) => {
  if (pathname === "/") return [businessName, "Overview"];
  if (pathname.startsWith("/orders/")) return [businessName, "Orders", "Order"];
  if (pathname === "/orders") return [businessName, "Orders"];
  if (pathname === "/logistics/report") return [businessName, "Logistics", "Delivery report"];
  if (pathname === "/logistics/new") return [businessName, "Logistics", "New delivery"];
  if (pathname.startsWith("/logistics/")) return [businessName, "Logistics", "Order"];
  if (pathname === "/logistics") return [businessName, "Logistics"];
  if (pathname === "/productivity") return [businessName, "Productivity"];
  if (pathname.startsWith("/finance-review/")) return [businessName, "Finance review", "Order"];
  if (pathname === "/finance-review") return [businessName, "Finance review"];
  if (pathname === "/exports") return [businessName, "Exports"];
  if (pathname === "/customer-comms") return [businessName, "Customer comms"];
  if (pathname === "/settings") return [businessName, "Settings"];
  if (pathname === "/diagnostics") return [businessName, "Diagnostics"];
  return [businessName];
};

const formatCompactCount = (value: number | null | undefined) => {
  const numeric = Number(value || 0);
  if (!Number.isFinite(numeric) || numeric < 0) return "0";
  if (numeric < 1000) return String(numeric);
  const compact = numeric / 1000;
  return `${compact.toFixed(compact >= 10 ? 0 : 1).replace(/\.0$/, "")}k`;
};

export const LoginPage = () => {
  const { login, loading, error } = useAuth();
  const options = useQuery({
    queryKey: ["auth-options"],
    queryFn: () => api<{ zoho_enabled: boolean }>("/auth/options"),
  });
  const zohoError = new URLSearchParams(window.location.search).get("auth_error") === "zoho_sign_in_failed";

  return (
    <main className="auth-shell">
      <section className="auth-card page-enter">
        <div className="brand-mark">B</div>
        <p className="eyebrow">BuyBetter operations</p>
        <h1>Run order work from one clean queue.</h1>
        <p className="muted">Sign in to print packing slips, move orders through QC, manage dispatch, and handle finance-sensitive exceptions.</p>
        {options.data?.zoho_enabled ? (
          <a className="dub-button dub-button-primary" href={`${API_BASE_URL}/auth/zoho/login`}>Sign in with Zoho</a>
        ) : null}
        {zohoError ? <p className="form-error" role="alert">Zoho sign-in failed. Try again with your assigned company account.</p> : null}
        <form
          className="login-form"
          onSubmit={(event) => {
            event.preventDefault();
            const form = new FormData(event.currentTarget);
            void login(String(form.get("email") || ""), String(form.get("password") || ""));
          }}
        >
          <label>
            Email
            <input name="email" type="email" autoComplete="email" required placeholder="name@buybetter.ng" />
          </label>
          <label>
            Password
            <input name="password" type="password" autoComplete="current-password" required placeholder="••••••••" />
          </label>
          {error ? <p className="form-error">{error}</p> : null}
          <button className="dub-button dub-button-primary" type="submit" disabled={loading}>
            {loading ? "Signing in..." : "Sign in"}
          </button>
        </form>
      </section>
    </main>
  );
};

export const AppShell = () => {
  const { user, loading, logout } = useAuth();
  const location = useLocation();
  const legacySettlementLocation = useMatch("/settlement-review");
  const financeSettlementLocation = useMatch("/finance-review");
  const navigate = useNavigate();
  const [accountMenuOpen, setAccountMenuOpen] = useState(false);
  const [sidebarState, setSidebarState] = useState<SidebarState>(() => (window.localStorage.getItem("ct.sidebar") === "icon" ? "icon" : "expanded"));
  const accountMenuRef = useRef<HTMLDivElement | null>(null);
  const overviewQuery = useQuery({
    queryKey: ["overview"],
    queryFn: () => api<OverviewResponse>("/overview"),
    enabled: Boolean(user),
  });

  useEffect(() => {
    if (!accountMenuOpen) return;

    const handlePointerDown = (event: PointerEvent) => {
      const menu = accountMenuRef.current;
      if (menu && event.target instanceof Node && !menu.contains(event.target)) setAccountMenuOpen(false);
    };
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setAccountMenuOpen(false);
    };

    document.addEventListener("pointerdown", handlePointerDown);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("pointerdown", handlePointerDown);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [accountMenuOpen]);

  useEffect(() => {
    window.localStorage.setItem("ct.sidebar", sidebarState);
  }, [sidebarState]);

  if (loading) return <LoadingState />;
  if (!user) return <LoginPage />;

  const currentRoute =
    routes.find((route) => routeMatchesLocation(route.path, location.pathname, location.search)) ||
    routes.find((route) => {
      const url = routeUrl(route.path);
      return !url.search && url.pathname !== "/" && location.pathname.startsWith(`${url.pathname}/`);
    }) ||
    firstAccessibleRoute(user);
  // Retired URLs show only the Odoo handoff, without reopening data access or navigation.
  const retiredSettlementHandoff = user.settlement_workspace_retired && (
    legacySettlementLocation ||
    (financeSettlementLocation && new URLSearchParams(location.search).get("tab") === "settlements")
  );
  const canAccessCurrentRoute = retiredSettlementHandoff ? canFinanceLane(user) : currentRoute.canAccess(user);
  const visibleRoutes = routes.filter((route) => route.nav && route.canAccess(user));
  const utilityRoutes = routes.filter((route) => !route.nav && route.canAccess(user) && ["settings", "diagnostics"].includes(route.key));
  const businessName = "BuyBetter";
  const breadcrumbs = breadcrumbsForPath(location.pathname, businessName);
  const navCountByRoute = {
    followUps: undefined,
    overview: undefined,
    orders: overviewQuery.data?.ready_to_pack,
    logistics: overviewQuery.data?.ready,
    productivity: undefined,
    financeReview: overviewQuery.data?.needs_attention,
    settlementBatches: undefined,
    exports: undefined,
    customerComms: overviewQuery.data?.needs_attention,
    settings: undefined,
    diagnostics: undefined,
  };
  const renderNavSection = (label: string, keys: readonly string[]) => {
    const items = visibleRoutes.filter((route) => keys.includes(route.key));
    if (!items.length) return null;
    return (
      <>
        <div className="ct-nav-section">{label}</div>
        {items.map((route) => {
          const Icon = routeIcons[route.key];
          const isActive = currentRoute.key === route.key;
          const count = navCountByRoute[route.key];
          return (
            <button
              key={route.key}
              className={`ct-nav-item ${isActive ? "is-active" : ""}`}
              type="button"
              title={route.label}
              onClick={() => navigate(route.path)}
            >
              <Icon size={16} className="ct-nav-icon" />
              <span className="ct-nav-label">{route.label}</span>
              {typeof count === "number" ? <span className="ct-nav-badge">{formatCompactCount(count)}</span> : null}
            </button>
          );
        })}
      </>
    );
  };

  return (
    <div className="ct-app" data-sidebar={sidebarState}>
      <aside className="ct-sidebar">
        <div className="ct-sidebar-head">
          <div className="ct-brand-mark">B</div>
          <div className="ct-brand-copy">
            <span className="ct-brand-name">BuyBetter</span>
            <span className="ct-brand-sub">Operations</span>
          </div>
        </div>

        <div className="ct-tenant" title="Workspace">
          <div className="ct-tenant-logo">CT</div>
          <div className="ct-tenant-meta">
            <span className="ct-tenant-name">Cart Titan</span>
            <span className="ct-tenant-plan">OPS CONSOLE · NGN</span>
          </div>
          <ChevronDown size={12} className="ct-tenant-chevron" />
        </div>

        <nav className="ct-nav" aria-label="Main navigation">
          {renderNavSection("Main", routeSections.main)}
          {renderNavSection("Control", routeSections.admin)}
        </nav>

        <div className="ct-sidebar-foot">
          <div className="ct-avatar">{(user.name || user.email || "OP").slice(0, 2).toUpperCase()}</div>
          <div className="ct-user-meta">
            <span className="ct-user-name">{user.name || "Operator"}</span>
          </div>
          <div className="account-menu-shell" ref={accountMenuRef}>
            <button className="ct-icon-button" type="button" onClick={() => setAccountMenuOpen((open) => !open)} aria-label="Open account menu" aria-expanded={accountMenuOpen}>
              <Settings size={14} />
            </button>
            {accountMenuOpen ? (
              <div className="account-menu">
                {utilityRoutes.map((route) => (
                  <button key={route.key} className="account-menu-item" type="button" onClick={() => { setAccountMenuOpen(false); navigate(route.path); }}>
                    {route.label}
                  </button>
                ))}
                <button className="account-menu-item" type="button" onClick={() => { setAccountMenuOpen(false); void logout(); }}>
                  Logout
                </button>
              </div>
            ) : null}
          </div>
        </div>
      </aside>

      <div className="ct-main">
        <header className="ct-topbar">
          <button
            type="button"
            className="ct-icon-button"
            title="Toggle sidebar"
            onClick={() => setSidebarState((state) => (state === "expanded" ? "icon" : "expanded"))}
          >
            <Sidebar size={15} />
          </button>
          <div className="ct-breadcrumb">
            {breadcrumbs.map((crumb, index) => (
              <span key={`${crumb}-${index}`}>
                {index > 0 ? <span className="ct-breadcrumb-sep">/</span> : null}
                <span className={index === breadcrumbs.length - 1 ? "is-current" : ""}>{crumb}</span>
              </span>
            ))}
          </div>
          <div className="ct-topbar-actions">
            <button className="ct-search-button" type="button">
              <Search size={14} />
              <span>Search orders, tracking, SKUs</span>
              <kbd>⌘K</kbd>
            </button>
            <button className="ct-icon-button" type="button" title="Activity">
              <Activity size={15} />
            </button>
            <button className="ct-icon-button" type="button" title="Notifications">
              <Bell size={15} />
            </button>
          </div>
        </header>
        <main className="ct-scroll">
          <div className="ct-route-stage">
            <div key={location.pathname} className="ct-route-content">
              <div className="page-stage">{canAccessCurrentRoute ? <Outlet /> : <BlockedState />}</div>
            </div>
          </div>
        </main>
      </div>
    </div>
  );
};
