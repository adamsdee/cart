import { LogisticsReportPage } from "../routes/logistics/LogisticsReportPage";
import { createBrowserRouter, Navigate } from "react-router-dom";
import { AppShell } from "./AppShell";
import { OverviewPage } from "../routes/overview/OverviewPage";
import { OrderDetailPage } from "../routes/orders/OrderDetailPage";
import { OrdersPage } from "../routes/orders/OrdersPage";
import { NewDeliveryPage } from "../routes/logistics/NewDeliveryPage";
import { FollowUpsPage } from "../routes/logistics/FollowUpsPage";
import { LogisticsPage } from "../routes/logistics/LogisticsPage";
import { FinanceReviewPage } from "../routes/finance-review/FinanceReviewPage";
import { ExportsPage } from "../routes/exports/ExportsPage";
import { ProductivityPage } from "../routes/productivity/ProductivityPage";
import { SettingsPage } from "../routes/settings/SettingsPage";
import { DiagnosticsPage } from "../routes/diagnostics/DiagnosticsPage";
import { CustomerCommsPage } from "../routes/customer-comms/CustomerCommsPage";
import { SettlementReviewPage } from "../routes/settlement-review/SettlementReviewPage";

export const router = createBrowserRouter([
  {
    path: "/",
    element: <AppShell />,
    children: [
      { index: true, element: <OverviewPage /> },
      { path: "orders", element: <OrdersPage /> },
      { path: "orders/:orderId", element: <OrderDetailPage routeKind="orders" /> },
      { path: "logistics", element: <LogisticsPage /> },
      { path: "follow-ups", element: <FollowUpsPage /> },
      { path: "logistics/new", element: <NewDeliveryPage /> },
      { path: "logistics/report", element: <LogisticsReportPage /> },
      { path: "logistics/:orderId", element: <OrderDetailPage routeKind="logistics" /> },
      { path: "productivity", element: <ProductivityPage /> },
      { path: "finance-review", element: <FinanceReviewPage /> },
      { path: "finance-review/:orderId", element: <OrderDetailPage routeKind="finance" /> },
      { path: "settlement-review", element: <SettlementReviewPage /> },
      { path: "exports", element: <ExportsPage /> },
      { path: "customer-comms", element: <CustomerCommsPage /> },
      { path: "settings", element: <SettingsPage /> },
      { path: "diagnostics", element: <DiagnosticsPage /> },
      { path: "*", element: <Navigate to="/" replace /> },
    ],
  },
]);
