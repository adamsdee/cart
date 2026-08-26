import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { firstAccessibleRoute, routes } from "./access";
import { useAuth } from "../shared/auth/AuthContext";
import { BlockedState, LoadingState } from "../shared/ui/StateViews";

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
      <section className="auth-card">
        <div className="brand-mark">BB</div>
        <p className="eyebrow">Cart Titan</p>
        <h1>Sign in</h1>
        <p className="muted">Use your Cart Titan staff account to access order operations.</p>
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
            <input name="email" type="email" autoComplete="username" required />
          </label>
          <label>
            Password
            <input name="password" type="password" autoComplete="current-password" required />
          </label>
          {error ? <p className="form-error">{error}</p> : null}
          <button className="dub-button primary" type="submit" disabled={loading}>
            {loading ? "Signing in" : "Sign in"}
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

  if (loading) return <LoadingState />;
  if (!user) return <LoginPage />;

  const currentRoute = routes.find((route) => route.path === location.pathname) || firstAccessibleRoute(user);
  const canAccessCurrentRoute = currentRoute.canAccess(user);
  const visibleRoutes = routes.filter((route) => route.nav && route.canAccess(user));
  const firstName = (user.name || "Operator").split(" ")[0];

  return (
    <div className="dub-page">
      <div className="dub-grid-bg" />
      <div className="dub-shell">
        <aside className="dub-sidebar">
          <div className="dub-brand">
            <div className="dub-brand-mark">BB</div>
            <div>
              <p className="dub-kicker">Cart Titan</p>
              <h2 className="dub-brand-title">Operations</h2>
            </div>
          </div>
          <nav className="dub-sidebar-nav" aria-label="Main navigation">
            {visibleRoutes.map((route) => (
              <NavLink key={route.key} to={route.path} end={route.path === "/"} className={({ isActive }) => `dub-sidebar-item ${isActive ? "active" : ""}`}>
                <span>{route.label}</span>
              </NavLink>
            ))}
          </nav>
          <div className="dub-side-card">
            <p className="dub-card-label">{getGreeting()}, {firstName}</p>
            <p className="muted">{user.email}</p>
            <div className="sidebar-actions">
              {routes.find((route) => route.key === "settings")?.canAccess(user) ? (
                <button className="dub-button secondary" type="button" onClick={() => navigate("/settings")}>
                  Settings
                </button>
              ) : null}
              {routes.find((route) => route.key === "diagnostics")?.canAccess(user) ? (
                <button className="dub-button secondary" type="button" onClick={() => navigate("/diagnostics")}>
                  Diagnostics
                </button>
              ) : null}
              <button className="dub-button secondary" type="button" onClick={() => void logout()}>
                Log out
              </button>
            </div>
          </div>
        </aside>
        <main className="dub-content workspace-column">{canAccessCurrentRoute ? <Outlet /> : <BlockedState />}</main>
      </div>
    </div>
  );
};
