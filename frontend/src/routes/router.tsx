import { createBrowserRouter, useRouteError } from "react-router-dom";

import ErrorState from "../components/common/ErrorState";
import AppLayout from "../layouts/AppLayout";
import RoleLayout from "../layouts/RoleLayout";
import CustomerDashboardPage from "../features/customer/pages/CustomerDashboardPage";
import CustomerMarketplacePage from "../features/customer/pages/CustomerMarketplacePage";
import CustomerProfilePage from "../features/customer/pages/CustomerProfilePage";
import ProfessionalDetailPage from "../features/customer/pages/ProfessionalDetailPage";
import HomePage from "../features/home/HomePage";
import LoginPage from "../features/auth/pages/LoginPage";
import RegisterPage from "../features/auth/pages/RegisterPage";
import VerifyEmailPage from "../features/auth/pages/VerifyEmailPage";
import WorkerDashboardPage from "../features/worker/pages/WorkerDashboardPage";
import { GuestOnlyRoute, RequireAuth } from "../features/auth/route-guards";

function RouteErrorPage() {
  const error = useRouteError();
  const message =
    error instanceof Error
      ? error.message
      : "This page could not be displayed.";

  return (
    <main className="mx-auto max-w-3xl px-5 py-16">
      <ErrorState message={message} />
    </main>
  );
}

export const router = createBrowserRouter([
  {
    path: "/",
    element: <AppLayout />,
    errorElement: <RouteErrorPage />,
    children: [
      { index: true, element: <HomePage /> },
      { path: "verify-email", element: <VerifyEmailPage /> },
      {
        element: <GuestOnlyRoute />,
        children: [
          { path: "login", element: <LoginPage /> },
          { path: "register", element: <RegisterPage /> },
        ],
      },
      {
        path: "customer",
        element: <RequireAuth role="customer" />,
        children: [
          {
            element: <RoleLayout audience="Customer" />,
            children: [
              { index: true, element: <CustomerDashboardPage /> },
              { path: "marketplace", element: <CustomerMarketplacePage /> },
              { path: "profile", element: <CustomerProfilePage /> },
              {
                path: "professionals/:professionalId",
                element: <ProfessionalDetailPage />,
              },
            ],
          },
        ],
      },
      {
        path: "worker",
        element: <RequireAuth role="worker" />,
        children: [
          {
            element: <RoleLayout audience="Worker" />,
            children: [{ index: true, element: <WorkerDashboardPage /> }],
          },
        ],
      },
    ],
  },
]);
