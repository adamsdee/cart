import { useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Outlet, useLocation, useNavigate } from "react-router-dom";
import { firstAccessibleRoute, routes } from "./access";
import { useAuth } from "../shared/auth/AuthContext";
import { BlockedState, LoadingState } from "../shared/ui/StateViews";
import { api } from "../shared/api/client";
import type { OverviewResponse } from "../shared/api/types";

const getGreeting = () => {
  const hour = new Date().getHours();
  if (hour < 12) return "Good morning";
  if (hour < 17) return "Good afternoon";
  return "Good evening";
};

export const LoginPage = () => {
  const { login, loading, error } = useAuth();

  return (
    <main className="auth-shell">
      <section className="auth-card page-enter">
        <div className="brand-mark">B</div>
        <p className="eyebrow">BuyBetter operations</p>
        <h1>Run order work from one clean queue.</h1>
        <p className="muted">Sign in to print packing slips, move orders through QC, manage dispatch, and handle finance-sensitive exceptions.</p>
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
  const navigate = useNavigate();
  const [accountMenuOpen, setAccountMenuOpen] = useState(false);
  const accountMenuRef = useRef<HTMLDivElement | null>(null);
  const overviewQuery = useQuery({
    queryKey: ["overview", "sidebar"],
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

  if (loading) return <LoadingState />;
  if (!user) return <LoginPage />;

  const currentRoute =
    routes.find((route) => route.path === location.pathname) ||
    routes.find((route) => route.path !== "/" && location.pathname.startsWith(`${route.path}/`)) ||
    firstAccessibleRoute(user);
  const canAccessCurrentRoute = currentRoute.canAccess(user);
  const visibleRoutes = routes.filter((route) => route.nav && route.canAccess(user));

  return (
    <div className="dub-page sticky-sidebar-shell">
      <div className="dub-grid-bg" aria-hidden="true" />
      <div className="dub-shell">
        <aside className="dub-sidebar">
          <div className="dub-brand">
            <div className="dub-brand-mark">B</div>
            <div>
              <p className="dub-kicker">BuyBetter</p>
              <h1 className="dub-brand-title">Ops Console</h1>
            </div>
          </div>
          <nav className="dub-sidebar-nav" aria-label="Main navigation">
            {visibleRoutes.map((route) => (
              <button
                key={route.key}
                className={`dub-sidebar-item ${currentRoute.key === route.key ? "is-active" : ""}`}
                type="button"
                onClick={() => navigate(route.path)}
              >
                <span>{route.label}</span>
              </button>
            ))}
          </nav>
          <div className="dub-side-card">
            <div className="dub-side-card-top">
              <span className="dub-feature-pill dub-pill-green">Daily pulse</span>
              <span className="dub-mono">{new Date().toLocaleDateString("en-GB", { day: "2-digit", month: "short" })}</span>
            </div>
            <p className="dub-side-stat">{overviewQuery.data?.ready_to_pack ?? 0}</p>
            <p className="dub-side-copy">Orders currently waiting to enter the pack-ready lane across the live operation.</p>
          </div>
          <div className="sidebar-user dub-sidebar-user">
            <div>
              <strong>{user.name || "Operator"}</strong>
              <span>{user.role_codes?.map((role) => role.replaceAll("_", " ")).join(", ") || "Signed in"}</span>
            </div>
            <div className="account-menu-shell" ref={accountMenuRef}>
              <button className="icon-btn" type="button" onClick={() => setAccountMenuOpen((open) => !open)} aria-label="Open account menu" aria-expanded={accountMenuOpen}>
                ⋯
              </button>
              {accountMenuOpen ? (
                <div className="account-menu">
                  {routes.find((route) => route.key === "settings")?.canAccess(user) ? (
                    <button className="account-menu-item" type="button" onClick={() => { setAccountMenuOpen(false); navigate("/settings"); }}>
                      Settings
                    </button>
                  ) : null}
                  {routes.find((route) => route.key === "diagnostics")?.canAccess(user) ? (
                    <button className="account-menu-item" type="button" onClick={() => { setAccountMenuOpen(false); navigate("/diagnostics"); }}>
                      Diagnostics
                    </button>
                  ) : null}
                  <button className="account-menu-item" type="button" onClick={() => { setAccountMenuOpen(false); void logout(); }}>
                    Logout
                  </button>
                </div>
              ) : null}
            </div>
          </div>
        </aside>
        <main className="dub-content workspace-column">
          <div className="page-stage">{canAccessCurrentRoute ? <Outlet /> : <BlockedState />}</div>
        </main>
      </div>
    </div>
  );
};
