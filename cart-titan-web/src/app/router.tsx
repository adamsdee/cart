import { createBrowserRouter, Navigate } from "react-router-dom";
import { AppShell } from "./AppShell";
import { OverviewPage } from "../routes/overview/OverviewPage";
import { OrdersPage } from "../routes/orders/OrdersPage";
import { LogisticsPage } from "../routes/logistics/LogisticsPage";
import { FinanceReviewPage } from "../routes/finance-review/FinanceReviewPage";
import { ExportsPage } from "../routes/exports/ExportsPage";
import { ProductivityPage } from "../routes/productivity/ProductivityPage";
import { SettingsPage } from "../routes/settings/SettingsPage";
import { DiagnosticsPage } from "../routes/diagnostics/DiagnosticsPage";
import { CustomerCommsPage } from "../routes/customer-comms/CustomerCommsPage";

export const router = createBrowserRouter([
  {
    path: "/",
    element: <AppShell />,
    children: [
      { index: true, element: <OverviewPage /> },
      { path: "orders", element: <OrdersPage /> },
      { path: "logistics", element: <LogisticsPage /> },
      { path: "productivity", element: <ProductivityPage /> },
      { path: "finance-review", element: <FinanceReviewPage /> },
      { path: "exports", element: <ExportsPage /> },
      { path: "customer-comms", element: <CustomerCommsPage /> },
      { path: "settings", element: <SettingsPage /> },
      { path: "diagnostics", element: <DiagnosticsPage /> },
      { path: "*", element: <Navigate to="/" replace /> },
    ],
  },
]);
