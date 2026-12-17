import { act, fireEvent, render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { MemoryRouter, Route, Routes } from "react-router-dom";

import type { AuthUserRead } from "../../api/generated/models";
import { AUTH_SESSION_EXPIRED_EVENT } from "../../api/client/axios-instance";
import { AuthProvider, useAuth } from "./AuthProvider";
import { endSession, restoreSession } from "./auth-api";
import { GuestOnlyRoute, RequireAuth } from "./route-guards";

vi.mock("./auth-api", () => ({
  authenticate: vi.fn(),
  endSession: vi.fn(),
  restoreSession: vi.fn(),
}));

const customer: AuthUserRead = {
  id: "00000000-0000-0000-0000-000000000001",
  email: "customer@example.com",
  role: "customer",
  is_active: true,
  is_verified: true,
  created_at: "2025-01-01T00:00:00Z",
};

const worker: AuthUserRead = {
  ...customer,
  id: "00000000-0000-0000-0000-000000000002",
  email: "worker@example.com",
  role: "worker",
};

function renderRoutes(path: string) {
  const queryClient = new QueryClient();
  const result = render(
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <MemoryRouter initialEntries={[path]}>
          <Routes>
            <Route element={<GuestOnlyRoute />}>
              <Route path="/login" element={<p>Login page</p>} />
            </Route>
            <Route element={<RequireAuth role="customer" />}>
              <Route
                path="/customer"
                element={
                  <>
                    <p>Customer workspace</p>
                    <TestLogoutButton />
                  </>
                }
              />
            </Route>
            <Route element={<RequireAuth role="worker" />}>
              <Route path="/worker" element={<p>Worker workspace</p>} />
            </Route>
          </Routes>
        </MemoryRouter>
      </AuthProvider>
    </QueryClientProvider>,
  );
  return { ...result, queryClient };
}

function TestLogoutButton() {
  const { logout } = useAuth();
  return (
    <button onClick={() => void logout()} type="button">
      Test logout
    </button>
  );
}

describe("authentication route guards", () => {
  beforeEach(() => {
    vi.mocked(restoreSession).mockResolvedValue(null);
    vi.mocked(endSession).mockResolvedValue();
  });

  it("redirects unauthenticated users from a protected route to login", async () => {
    renderRoutes("/customer");

    expect(await screen.findByText("Login page")).toBeInTheDocument();
  });

  it("allows the authenticated user into the matching role route", async () => {
    vi.mocked(restoreSession).mockResolvedValue(customer);
    renderRoutes("/customer");

    expect(await screen.findByText("Customer workspace")).toBeInTheDocument();
  });

  it("redirects an authenticated user to their own role route", async () => {
    vi.mocked(restoreSession).mockResolvedValue(worker);
    renderRoutes("/customer");

    expect(await screen.findByText("Worker workspace")).toBeInTheDocument();
  });

  it("redirects an authenticated user away from the guest login route", async () => {
    vi.mocked(restoreSession).mockResolvedValue(customer);
    renderRoutes("/login");

    expect(await screen.findByText("Customer workspace")).toBeInTheDocument();
    expect(screen.queryByText("Login page")).not.toBeInTheDocument();
  });

  it("clears cached account data when the session expires", async () => {
    vi.mocked(restoreSession).mockResolvedValue(customer);
    const { queryClient } = renderRoutes("/customer");
    queryClient.setQueryData(["customer", "requests"], ["private customer data"]);
    expect(await screen.findByText("Customer workspace")).toBeInTheDocument();

    act(() => {
      window.dispatchEvent(new Event(AUTH_SESSION_EXPIRED_EVENT));
    });

    expect(await screen.findByText("Login page")).toBeInTheDocument();
    expect(queryClient.getQueryData(["customer", "requests"])).toBeUndefined();
  });

  it("clears cached account data after logout", async () => {
    vi.mocked(restoreSession).mockResolvedValue(customer);
    const { queryClient } = renderRoutes("/customer");
    queryClient.setQueryData(["customer", "requests"], ["private customer data"]);
    expect(await screen.findByText("Customer workspace")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Test logout" }));

    expect(await screen.findByText("Login page")).toBeInTheDocument();
    expect(queryClient.getQueryData(["customer", "requests"])).toBeUndefined();
  });
});
