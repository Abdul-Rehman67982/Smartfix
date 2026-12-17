import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { MemoryRouter, Route, Routes } from "react-router-dom";

import type {
  AuthUserRead,
  RequestStatusHistoryRead,
  ServiceRequestRead,
  WorkerVerificationStatusRead,
} from "../../../api/generated/models";
import {
  getMyVerificationStatusApiV1WorkersMeVerificationGet,
  submitMyVerificationApiV1WorkersMeVerificationPost,
} from "../../../api/generated/professional-verification/professional-verification";
import {
  getServiceRequestApiV1RequestsRequestIdGet,
  getServiceRequestHistoryApiV1RequestsRequestIdHistoryGet,
  startServiceRequestApiV1RequestsRequestIdStartPost,
  submitServiceRequestCompletionApiV1RequestsRequestIdSubmitCompletionPost,
} from "../../../api/generated/service-requests/service-requests";
import {
  acceptServiceRequestApiV1WorkerRequestsRequestIdAcceptPost,
  availableServiceRequestsApiV1WorkerRequestsGet,
  myAssignedRequestsApiV1WorkerRequestsMyGet,
  rejectServiceRequestApiV1WorkerRequestsRequestIdRejectPost,
} from "../../../api/generated/worker-service-requests/worker-service-requests";
import { AuthProvider } from "../../auth/AuthProvider";
import { restoreSession } from "../../auth/auth-api";
import { RequireAuth } from "../../auth/route-guards";
import WorkerDashboardPage from "./WorkerDashboardPage";

vi.mock("../../auth/auth-api", () => ({
  authenticate: vi.fn(),
  endSession: vi.fn(),
  restoreSession: vi.fn(),
}));
vi.mock(
  "../../../api/generated/worker-service-requests/worker-service-requests",
  () => ({
    acceptServiceRequestApiV1WorkerRequestsRequestIdAcceptPost: vi.fn(),
    availableServiceRequestsApiV1WorkerRequestsGet: vi.fn(),
    myAssignedRequestsApiV1WorkerRequestsMyGet: vi.fn(),
    rejectServiceRequestApiV1WorkerRequestsRequestIdRejectPost: vi.fn(),
  }),
);
vi.mock(
  "../../../api/generated/service-requests/service-requests",
  () => ({
    getServiceRequestApiV1RequestsRequestIdGet: vi.fn(),
    getServiceRequestHistoryApiV1RequestsRequestIdHistoryGet: vi.fn(),
    startServiceRequestApiV1RequestsRequestIdStartPost: vi.fn(),
    submitServiceRequestCompletionApiV1RequestsRequestIdSubmitCompletionPost:
      vi.fn(),
  }),
);
vi.mock(
  "../../../api/generated/professional-verification/professional-verification",
  () => ({
    getMyVerificationStatusApiV1WorkersMeVerificationGet: vi.fn(),
    submitMyVerificationApiV1WorkersMeVerificationPost: vi.fn(),
  }),
);

const workerUser: AuthUserRead = {
  id: "00000000-0000-0000-0000-000000000001",
  email: "worker@example.com",
  role: "worker",
  is_active: true,
  is_verified: true,
  created_at: "2025-01-01T00:00:00Z",
};

const customerUser: AuthUserRead = {
  ...workerUser,
  id: "00000000-0000-0000-0000-000000000002",
  email: "customer@example.com",
  role: "customer",
};

const availableRequest: ServiceRequestRead = {
  id: "00000000-0000-0000-0000-000000000101",
  description: "Repair a leaking kitchen tap.",
  status: "pending",
  created_at: "2025-04-03T10:00:00Z",
  updated_at: "2025-04-03T10:00:00Z",
  images: [],
  has_audio: false,
};

const acceptedRequest: ServiceRequestRead = {
  ...availableRequest,
  status: "accepted",
  worker: {
    id: "00000000-0000-0000-0000-000000000201",
    full_name: "Worker Account",
  },
};

const inProgressRequest: ServiceRequestRead = {
  ...acceptedRequest,
  status: "in_progress",
};

const completionSubmittedRequest: ServiceRequestRead = {
  ...acceptedRequest,
  status: "completion_submitted",
};

const history: RequestStatusHistoryRead[] = [
  {
    id: "00000000-0000-0000-0000-000000000302",
    request_id: acceptedRequest.id,
    previous_status: "accepted",
    new_status: "in_progress",
    changed_by_user_id: workerUser.id,
    created_at: "2025-04-04T10:00:00Z",
  },
  {
    id: "00000000-0000-0000-0000-000000000301",
    request_id: acceptedRequest.id,
    previous_status: null,
    new_status: "pending",
    changed_by_user_id: "00000000-0000-0000-0000-000000000401",
    created_at: "2025-04-03T10:00:00Z",
  },
];

const verificationStatus: WorkerVerificationStatusRead = {
  status: "not_submitted",
  provider_type: "individual",
  submitted_at: null,
  reviewed_at: null,
  review_note: null,
  document_count: 0,
};

function renderDashboard(path = "/worker") {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <MemoryRouter initialEntries={[path]}>
          <Routes>
            <Route element={<RequireAuth role="worker" />}>
              <Route path="/worker" element={<WorkerDashboardPage />} />
            </Route>
            <Route element={<RequireAuth role="customer" />}>
              <Route path="/customer" element={<p>Customer-only area</p>} />
            </Route>
            <Route path="/login" element={<p>Login page</p>} />
          </Routes>
        </MemoryRouter>
      </AuthProvider>
    </QueryClientProvider>,
  );
}

function apiError(status: number) {
  return Object.assign(new Error("Request failed"), {
    isAxiosError: true,
    response: { status, data: { error: { message: "private server detail" } } },
  });
}

describe("worker dashboard", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(restoreSession).mockResolvedValue(workerUser);
    vi.mocked(availableServiceRequestsApiV1WorkerRequestsGet).mockResolvedValue(
      [],
    );
    vi.mocked(myAssignedRequestsApiV1WorkerRequestsMyGet).mockResolvedValue(
      [],
    );
    vi.mocked(
      getMyVerificationStatusApiV1WorkersMeVerificationGet,
    ).mockResolvedValue(verificationStatus);
    vi.mocked(
      submitMyVerificationApiV1WorkersMeVerificationPost,
    ).mockResolvedValue({ ...verificationStatus, status: "pending" });
    vi.mocked(getServiceRequestApiV1RequestsRequestIdGet).mockResolvedValue(
      acceptedRequest,
    );
    vi.mocked(
      getServiceRequestHistoryApiV1RequestsRequestIdHistoryGet,
    ).mockResolvedValue([]);
    vi.mocked(
      acceptServiceRequestApiV1WorkerRequestsRequestIdAcceptPost,
    ).mockResolvedValue(acceptedRequest);
    vi.mocked(
      rejectServiceRequestApiV1WorkerRequestsRequestIdRejectPost,
    ).mockResolvedValue(availableRequest);
    vi.mocked(
      startServiceRequestApiV1RequestsRequestIdStartPost,
    ).mockResolvedValue(inProgressRequest);
    vi.mocked(
      submitServiceRequestCompletionApiV1RequestsRequestIdSubmitCompletionPost,
    ).mockResolvedValue(completionSubmittedRequest);
  });

  it("redirects unauthenticated users away from the worker dashboard", async () => {
    vi.mocked(restoreSession).mockResolvedValue(null);
    renderDashboard();

    expect(await screen.findByText("Login page")).toBeInTheDocument();
    expect(availableServiceRequestsApiV1WorkerRequestsGet).not.toHaveBeenCalled();
  });

  it("redirects customer accounts from the worker route to their customer route", async () => {
    vi.mocked(restoreSession).mockResolvedValue(customerUser);
    renderDashboard();

    expect(await screen.findByText("Customer-only area")).toBeInTheDocument();
    expect(
      screen.queryByRole("heading", { name: "Worker dashboard" }),
    ).not.toBeInTheDocument();
  });

  it("redirects workers away from the customer-only route", async () => {
    renderDashboard("/customer");

    expect(
      await screen.findByRole("heading", { name: "Welcome back" }),
    ).toBeInTheDocument();
    expect(screen.queryByText("Customer-only area")).not.toBeInTheDocument();
  });

  it("loads available and assigned requests with worker account details", async () => {
    vi.mocked(availableServiceRequestsApiV1WorkerRequestsGet).mockResolvedValue(
      [availableRequest],
    );
    vi.mocked(myAssignedRequestsApiV1WorkerRequestsMyGet).mockResolvedValue([
      acceptedRequest,
    ]);
    renderDashboard();

    expect(
      await screen.findAllByText("Repair a leaking kitchen tap."),
    ).toHaveLength(2);
    expect(screen.getAllByText("Pending").length).toBeGreaterThan(0);
    expect(screen.getByText("Accepted")).toBeInTheDocument();
    expect(screen.getByText("worker@example.com")).toBeInTheDocument();
    expect(availableServiceRequestsApiV1WorkerRequestsGet).toHaveBeenCalledOnce();
    expect(myAssignedRequestsApiV1WorkerRequestsMyGet).toHaveBeenCalledOnce();
  });

  it("submits identity documents for review without granting verification", async () => {
    vi.mocked(getMyVerificationStatusApiV1WorkersMeVerificationGet)
      .mockResolvedValueOnce(verificationStatus)
      .mockResolvedValue({ ...verificationStatus, status: "pending" });
    renderDashboard();

    expect(await screen.findByText("Status: Not submitted")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Identity document"), {
      target: {
        files: [
          new File(["%PDF-1.4 test"], "identity.pdf", {
            type: "application/pdf",
          }),
        ],
      },
    });
    fireEvent.click(
      screen.getByRole("button", { name: "Submit for verification" }),
    );

    expect(
      await screen.findByText("Status: Under review"),
    ).toBeInTheDocument();
    expect(
      submitMyVerificationApiV1WorkersMeVerificationPost,
    ).toHaveBeenCalledWith({
      document_types: ["identity"],
      documents: [expect.any(File)],
    });
  });

  it("accepts an available request and refreshes the assigned list", async () => {
    vi.mocked(availableServiceRequestsApiV1WorkerRequestsGet)
      .mockResolvedValueOnce([availableRequest])
      .mockResolvedValue([]);
    vi.mocked(myAssignedRequestsApiV1WorkerRequestsMyGet)
      .mockResolvedValueOnce([])
      .mockResolvedValue([acceptedRequest]);
    renderDashboard();

    fireEvent.click(
      await screen.findByRole("button", { name: "Accept request" }),
    );

    expect(
      await screen.findByText(
        "Request accepted and added to your assigned work.",
      ),
    ).toBeInTheDocument();
    expect(
      await screen.findByRole("button", { name: "Start work" }),
    ).toBeInTheDocument();
    expect(
      acceptServiceRequestApiV1WorkerRequestsRequestIdAcceptPost,
    ).toHaveBeenCalledWith(availableRequest.id);
  });

  it("hides a pending request only from this worker’s available list", async () => {
    vi.mocked(availableServiceRequestsApiV1WorkerRequestsGet)
      .mockResolvedValueOnce([availableRequest])
      .mockResolvedValue([]);
    renderDashboard();

    fireEvent.click(
      await screen.findByRole("button", { name: "Hide request" }),
    );

    expect(
      await screen.findByText(
        "Request hidden from your available list. Its status is unchanged.",
      ),
    ).toBeInTheDocument();
    expect(await screen.findByText("No available requests")).toBeInTheDocument();
    expect(
      rejectServiceRequestApiV1WorkerRequestsRequestIdRejectPost,
    ).toHaveBeenCalledWith(availableRequest.id);
  });

  it("starts accepted work and exposes the next valid lifecycle action", async () => {
    vi.mocked(myAssignedRequestsApiV1WorkerRequestsMyGet)
      .mockResolvedValueOnce([acceptedRequest])
      .mockResolvedValue([inProgressRequest]);
    renderDashboard();

    fireEvent.click(await screen.findByRole("button", { name: "Start work" }));

    expect(await screen.findByText("Work started.")).toBeInTheDocument();
    expect(
      await screen.findByRole("button", { name: "Submit completion" }),
    ).toBeInTheDocument();
    expect(
      startServiceRequestApiV1RequestsRequestIdStartPost,
    ).toHaveBeenCalledWith(acceptedRequest.id);
  });

  it("submits completion without offering worker confirmation", async () => {
    vi.mocked(myAssignedRequestsApiV1WorkerRequestsMyGet)
      .mockResolvedValueOnce([inProgressRequest])
      .mockResolvedValue([completionSubmittedRequest]);
    renderDashboard();

    fireEvent.click(
      await screen.findByRole("button", { name: "Submit completion" }),
    );

    expect(
      await screen.findByText(
        "Completion submitted for customer confirmation.",
      ),
    ).toBeInTheDocument();
    expect(
      await screen.findByText(
        "Waiting for the customer to confirm completion.",
      ),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: /confirm completion/i }),
    ).not.toBeInTheDocument();
    expect(
      submitServiceRequestCompletionApiV1RequestsRequestIdSubmitCompletionPost,
    ).toHaveBeenCalledWith(inProgressRequest.id);
  });

  it("loads assigned request history in chronological order", async () => {
    vi.mocked(myAssignedRequestsApiV1WorkerRequestsMyGet).mockResolvedValue([
      acceptedRequest,
    ]);
    vi.mocked(
      getServiceRequestHistoryApiV1RequestsRequestIdHistoryGet,
    ).mockResolvedValue(history);
    renderDashboard();

    fireEvent.click(await screen.findByRole("button", { name: "View details" }));
    expect(
      await screen.findByText("Request created · Pending"),
    ).toBeInTheDocument();
    const timeline = screen.getByRole("list", {
      name: "Request status history",
    });
    const timelineText = timeline.textContent ?? "";
    expect(timelineText.indexOf("Request created · Pending")).toBeLessThan(
      timelineText.indexOf("Accepted → In progress"),
    );
    expect(
      getServiceRequestApiV1RequestsRequestIdGet,
    ).toHaveBeenCalledWith(acceptedRequest.id);
    expect(
      getServiceRequestHistoryApiV1RequestsRequestIdHistoryGet,
    ).toHaveBeenCalledWith(acceptedRequest.id);
  });

  it("shows loading and empty states", async () => {
    vi.mocked(availableServiceRequestsApiV1WorkerRequestsGet).mockImplementation(
      () => new Promise(() => {}),
    );
    vi.mocked(myAssignedRequestsApiV1WorkerRequestsMyGet).mockImplementation(
      () => new Promise(() => {}),
    );
    renderDashboard();

    expect(await screen.findByText("Loading available requests")).toBeInTheDocument();
    expect(screen.getByText("Loading assigned requests")).toBeInTheDocument();
  });

  it("shows empty states when the API returns no requests", async () => {
    renderDashboard();

    expect(await screen.findByText("No available requests")).toBeInTheDocument();
    expect(screen.getByText("No assigned requests")).toBeInTheDocument();
  });

  it("shows a safe API error and retries the available-request query", async () => {
    vi.mocked(availableServiceRequestsApiV1WorkerRequestsGet)
      .mockRejectedValueOnce(apiError(503))
      .mockResolvedValueOnce([availableRequest]);
    renderDashboard();

    expect(
      await screen.findByText(
        "SmartFix is temporarily unavailable. Please try again shortly.",
      ),
    ).toBeInTheDocument();
    fireEvent.click(
      screen.getByRole("button", { name: "Retry available requests" }),
    );

    expect(
      await screen.findByRole("button", { name: "Accept request" }),
    ).toBeInTheDocument();
    await waitFor(() => {
      expect(availableServiceRequestsApiV1WorkerRequestsGet).toHaveBeenCalledTimes(
        2,
      );
    });
  });
});
