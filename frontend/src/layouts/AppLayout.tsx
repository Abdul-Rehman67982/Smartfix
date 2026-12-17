import { useState } from "react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";

import { getAuthErrorMessage } from "../features/auth/auth-errors";
import { homePathForRole } from "../features/auth/route-guards";
import { useAuth } from "../features/auth/AuthProvider";

const navLinkClass = ({ isActive }: { isActive: boolean }) =>
  `rounded-lg px-3 py-2 text-sm font-medium transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-green-700 ${
    isActive
      ? "bg-gray-100 text-gray-950"
      : "text-gray-600 hover:bg-gray-50 hover:text-gray-950"
  }`;

export default function AppLayout() {
  const { status, user, logout } = useAuth();
  const navigate = useNavigate();
  const [logoutError, setLogoutError] = useState<string | null>(null);
  const [isLoggingOut, setIsLoggingOut] = useState(false);

  async function handleLogout() {
    if (isLoggingOut) {
      return;
    }
    setIsLoggingOut(true);
    setLogoutError(null);
    try {
      await logout();
      navigate("/login", { replace: true });
    } catch (error) {
      setLogoutError(getAuthErrorMessage(error, "logout"));
    } finally {
      setIsLoggingOut(false);
    }
  }

  return (
    <div className="min-h-screen bg-white text-gray-950">
      <a
        className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-10 focus:rounded-lg focus:bg-white focus:px-4 focus:py-2"
        href="#main-content"
      >
        Skip to content
      </a>
      <header className="border-b border-gray-200">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-5 py-4">
          <NavLink
            aria-label="SmartFix home"
            className="text-xl font-bold tracking-tight text-gray-950"
            to="/"
          >
            SmartFix<span className="text-green-600">.</span>
          </NavLink>
          <nav aria-label="Main navigation" className="flex flex-wrap gap-1">
            {status === "authenticated" && user ? (
              <>
                <NavLink className={navLinkClass} to={homePathForRole(user.role)}>
                  {user.role === "customer" ? "Customer" : "Worker"}
                </NavLink>
                <button
                  className="rounded-lg px-3 py-2 text-sm font-medium text-gray-600 transition-colors hover:bg-gray-50 hover:text-gray-950 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-green-700 disabled:cursor-wait disabled:opacity-60"
                  disabled={isLoggingOut}
                  onClick={() => void handleLogout()}
                  type="button"
                >
                  {isLoggingOut ? "Signing out…" : "Log out"}
                </button>
              </>
            ) : status === "loading" ? (
              <span className="px-3 py-2 text-sm text-gray-500" role="status">
                Checking session
              </span>
            ) : (
              <>
                <NavLink className={navLinkClass} to="/login">
                  Log in
                </NavLink>
                <NavLink className={navLinkClass} to="/register">
                  Register
                </NavLink>
              </>
            )}
          </nav>
        </div>
        {logoutError && (
          <p
            className="mx-auto max-w-6xl px-5 pb-3 text-sm text-red-700"
            role="alert"
          >
            {logoutError}
          </p>
        )}
      </header>
      <main className="mx-auto min-h-[calc(100vh-73px)] max-w-6xl px-5 py-8" id="main-content">
        <Outlet />
      </main>
    </div>
  );
}
