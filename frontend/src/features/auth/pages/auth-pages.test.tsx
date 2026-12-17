import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { MemoryRouter, Route, Routes } from "react-router-dom";

import type {
  AuthUserRead,
  CustomerRead,
  WorkerRead,
} from "../../../api/generated/models";
import { AuthProvider } from "../AuthProvider";
import {
  authenticate,
  resendVerificationEmail,
  restoreSession,
} from "../auth-api";
import { GuestOnlyRoute, RequireAuth } from "../route-guards";
import LoginPage from "./LoginPage";
import RegisterPage from "./RegisterPage";
import {
  registerCustomerApiV1CustomersRegisterPost,
} from "../../../api/generated/customers/customers";
import {
  registerWorkerApiV1WorkersRegisterPost,
} from "../../../api/generated/workers/workers";

vi.mock("../auth-api", () => ({
  authenticate: vi.fn(),
  endSession: vi.fn(),
  resendVerificationEmail: vi.fn(),
  restoreSession: vi.fn(),
}));
vi.mock("../../../api/generated/customers/customers", () => ({
  registerCustomerApiV1CustomersRegisterPost: vi.fn(),
}));
vi.mock("../../../api/generated/workers/workers", () => ({
  registerWorkerApiV1WorkersRegisterPost: vi.fn(),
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

const customerProfile: CustomerRead = {
  id: "00000000-0000-0000-0000-000000000003",
  user_id: customer.id,
  email: customer.email,
  full_name: "Ayesha Khan",
  phone_number: "+923001234567",
  address: "12 Main Road",
  city: "Lahore",
  created_at: "2025-01-01T00:00:00Z",
  updated_at: "2025-01-01T00:00:00Z",
};

const workerProfile: WorkerRead = {
  id: "00000000-0000-0000-0000-000000000004",
  user_id: worker.id,
  email: worker.email,
  full_name: "Ayesha Khan",
  phone_number: "+923001234567",
  bio: null,
  skills: [],
  experience_years: 0,
  service_areas: [],
  is_available: true,
  created_at: "2025-01-01T00:00:00Z",
  updated_at: "2025-01-01T00:00:00Z",
};

function renderAuthPages(path: string) {
  const queryClient = new QueryClient();
  return render(
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <MemoryRouter initialEntries={[path]}>
          <Routes>
            <Route element={<GuestOnlyRoute />}>
              <Route path="/login" element={<LoginPage />} />
              <Route path="/register" element={<RegisterPage />} />
            </Route>
            <Route element={<RequireAuth role="customer" />}>
              <Route path="/customer" element={<p>Customer workspace</p>} />
            </Route>
            <Route element={<RequireAuth role="worker" />}>
              <Route path="/worker" element={<p>Worker workspace</p>} />
            </Route>
          </Routes>
        </MemoryRouter>
      </AuthProvider>
    </QueryClientProvider>,
  );
}

function fillSharedRegistrationFields() {
  fireEvent.change(screen.getByLabelText("Full name"), {
    target: { value: "Ayesha Khan" },
  });
  fireEvent.change(screen.getByLabelText("Email"), {
    target: { value: "ayesha@example.com" },
  });
  fireEvent.change(screen.getByLabelText("Password"), {
    target: { value: "correct-horse" },
  });
  fireEvent.change(screen.getByLabelText("Phone number"), {
    target: { value: "+923001234567" },
  });
}

describe("authentication pages", () => {
  beforeEach(() => {
    vi.mocked(restoreSession).mockResolvedValue(null);
    vi.mocked(resendVerificationEmail).mockResolvedValue(undefined);
    vi.mocked(registerCustomerApiV1CustomersRegisterPost).mockResolvedValue(
      customerProfile,
    );
    vi.mocked(registerWorkerApiV1WorkersRegisterPost).mockResolvedValue(
      workerProfile,
    );
  });

  it("submits only email and password then redirects by the returned role", async () => {
    vi.mocked(authenticate).mockResolvedValue(worker);
    renderAuthPages("/login");

    fireEvent.change(await screen.findByLabelText("Email"), {
      target: { value: " worker@example.com " },
    });
    fireEvent.change(screen.getByLabelText("Password"), {
      target: { value: "correct-horse" },
    });
    fireEvent.submit(screen.getByRole("form", { name: "Log in" }));

    expect(await screen.findByText("Worker workspace")).toBeInTheDocument();
    expect(authenticate).toHaveBeenCalledWith({
      email: "worker@example.com",
      password: "correct-horse",
    });
  });

  it("submits the exact customer registration schema without auto-login", async () => {
    renderAuthPages("/register");
    await screen.findByLabelText("Full name");
    fillSharedRegistrationFields();
    fireEvent.change(screen.getByLabelText("Address"), {
      target: { value: "12 Main Road" },
    });
    fireEvent.change(screen.getByLabelText("City"), {
      target: { value: "Lahore" },
    });
    fireEvent.submit(screen.getByRole("form", { name: "Create account" }));

    expect(await screen.findByRole("dialog")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Verify your email" })).toBeInTheDocument();
    expect(screen.getByText("ayesha@example.com")).toBeInTheDocument();
    expect(registerCustomerApiV1CustomersRegisterPost).toHaveBeenCalledWith({
      email: "ayesha@example.com",
      password: "correct-horse",
      full_name: "Ayesha Khan",
      phone_number: "+923001234567",
      address: "12 Main Road",
      city: "Lahore",
    });
    expect(authenticate).not.toHaveBeenCalled();
  });

  it("can request another verification email from the registration dialog", async () => {
    renderAuthPages("/register");
    await screen.findByLabelText("Full name");
    fillSharedRegistrationFields();
    fireEvent.change(screen.getByLabelText("Address"), {
      target: { value: "12 Main Road" },
    });
    fireEvent.change(screen.getByLabelText("City"), {
      target: { value: "Lahore" },
    });
    fireEvent.submit(screen.getByRole("form", { name: "Create account" }));

    fireEvent.click(await screen.findByRole("button", { name: "Resend email" }));
    expect(await screen.findByRole("status")).toHaveTextContent(
      "If this account needs verification",
    );
    expect(resendVerificationEmail).toHaveBeenCalledWith({
      email: "ayesha@example.com",
    });
  });

  it("shows resend recovery when registration email delivery fails", async () => {
    const deliveryError = Object.assign(new Error("Email delivery failed."), {
      isAxiosError: true,
      response: {
        status: 503,
        data: {
          error: {
            code: "auth_email_delivery_failed",
            message: "Email delivery failed.",
          },
        },
      },
    });
    vi.mocked(registerCustomerApiV1CustomersRegisterPost).mockRejectedValue(
      deliveryError,
    );
    renderAuthPages("/register");
    await screen.findByLabelText("Full name");
    fillSharedRegistrationFields();
    fireEvent.change(screen.getByLabelText("Address"), {
      target: { value: "12 Main Road" },
    });
    fireEvent.change(screen.getByLabelText("City"), {
      target: { value: "Lahore" },
    });
    fireEvent.submit(screen.getByRole("form", { name: "Create account" }));

    expect(await screen.findByRole("dialog")).toHaveTextContent(
      "Your account was created, but SmartFix could not send the verification email.",
    );
    fireEvent.click(screen.getByRole("button", { name: "Resend email" }));
    await waitFor(() => {
      expect(resendVerificationEmail).toHaveBeenCalledWith({
        email: "ayesha@example.com",
      });
    });
  });

  it("submits the exact worker registration schema", async () => {
    renderAuthPages("/register");
    fireEvent.change(await screen.findByLabelText("Account type"), {
      target: { value: "worker" },
    });
    fillSharedRegistrationFields();
    fireEvent.change(screen.getByLabelText("Professional bio (optional)"), {
      target: { value: "Experienced home-services professional" },
    });
    fireEvent.change(
      screen.getByLabelText("Skills (comma-separated, optional)"),
      { target: { value: "Plumbing, Electrical" } },
    );
    fireEvent.change(screen.getByLabelText("Experience (years)"), {
      target: { value: "4" },
    });
    fireEvent.change(
      screen.getByLabelText("Service areas (comma-separated, optional)"),
      { target: { value: "Lahore, Islamabad" } },
    );
    fireEvent.submit(screen.getByRole("form", { name: "Create account" }));

    await waitFor(() => {
      expect(registerWorkerApiV1WorkersRegisterPost).toHaveBeenCalledWith({
        email: "ayesha@example.com",
        password: "correct-horse",
        full_name: "Ayesha Khan",
        phone_number: "+923001234567",
        bio: "Experienced home-services professional",
        skills: ["Plumbing", "Electrical"],
        experience_years: 4,
        service_areas: ["Lahore", "Islamabad"],
        is_available: true,
      });
    });
    expect(authenticate).not.toHaveBeenCalled();
  });
});
