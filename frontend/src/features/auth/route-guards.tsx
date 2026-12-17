import { Navigate, Outlet } from "react-router-dom";

import type { UserRole } from "../../api/generated/models";
import ErrorState from "../../components/common/ErrorState";
import LoadingState from "../../components/common/LoadingState";
import { useAuth } from "./AuthProvider";

export function homePathForRole(role: UserRole): string {
  return role === "customer" ? "/customer" : "/worker";
}

function SessionState() {
  const { status, errorMessage, retrySession } = useAuth();

  if (status === "loading") {
    return <LoadingState label="Restoring your session" />;
  }

  if (status === "error") {
    return (
      <div className="space-y-4">
        <ErrorState
          title="Session unavailable"
          message={errorMessage ?? "We couldn't restore your session."}
        />
        <button
          className="rounded-xl border border-gray-300 px-4 py-2 text-sm font-semibold text-gray-800 hover:bg-gray-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-green-700"
          onClick={() => void retrySession()}
          type="button"
        >
          Try again
        </button>
      </div>
    );
  }

  return null;
}

interface RequireAuthProps {
  role: UserRole;
}

export function RequireAuth({ role }: RequireAuthProps) {
  const { status, user } = useAuth();

  if (status === "loading" || status === "error") {
    return <SessionState />;
  }
  if (status === "unauthenticated" || !user) {
    return <Navigate replace to="/login" />;
  }
  if (user.role !== role) {
    return <Navigate replace to={homePathForRole(user.role)} />;
  }
  return <Outlet />;
}

export function GuestOnlyRoute() {
  const { status, user } = useAuth();

  if (status === "loading" || status === "error") {
    return <SessionState />;
  }
  if (status === "authenticated" && user) {
    return <Navigate replace to={homePathForRole(user.role)} />;
  }
  return <Outlet />;
}
