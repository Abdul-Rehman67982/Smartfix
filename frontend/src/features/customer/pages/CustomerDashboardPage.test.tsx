import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type {
  AuthUserRead,
  ProfessionalReviewRead,
  RequestStatusHistoryRead,
  ServiceRequestRead,
} from "../../../api/generated/models";
import {
  confirmServiceRequestCompletionApiV1RequestsRequestIdConfirmCompletionPost,
  createServiceRequestApiV1RequestsPost,
  getReviewForServiceRequestApiV1RequestsRequestIdReviewGet,
  getServiceRequestApiV1RequestsRequestIdGet,
  getServiceRequestHistoryApiV1RequestsRequestIdHistoryGet,
  myServiceRequestsApiV1RequestsMyGet,
  reviewCompletedServiceRequestApiV1RequestsRequestIdReviewPost,
} from "../../../api/generated/service-requests/service-requests";
import { getMyCustomerProfileApiV1CustomersMeGet } from "../../../api/generated/customers/customers";
import { AuthProvider } from "../../auth/AuthProvider";
import { restoreSession } from "../../auth/auth-api";
import CustomerDashboardPage from "./CustomerDashboardPage";

vi.mock("../../auth/auth-api", () => ({
  authenticate: vi.fn(),
  endSession: vi.fn(),
  restoreSession: vi.fn(),
}));
vi.mock("../../../api/generated/service-requests/service-requests", () => ({
  confirmServiceRequestCompletionApiV1RequestsRequestIdConfirmCompletionPost:
    vi.fn(),
  createServiceRequestApiV1RequestsPost: vi.fn(),
  getReviewForServiceRequestApiV1RequestsRequestIdReviewGet: vi.fn(),
  getServiceRequestApiV1RequestsRequestIdGet: vi.fn(),
  getServiceRequestHistoryApiV1RequestsRequestIdHistoryGet: vi.fn(),
  myServiceRequestsApiV1RequestsMyGet: vi.fn(),
  reviewCompletedServiceRequestApiV1RequestsRequestIdReviewPost: vi.fn(),
}));
vi.mock("../../../api/generated/customers/customers", () => ({
  getMyCustomerProfileApiV1CustomersMeGet: vi.fn(),
}));

const user: AuthUserRead = {
  id: "00000000-0000-0000-0000-000000000001",
  email: "customer@example.com",
  role: "customer",
  is_active: true,
  is_verified: true,
  created_at: "2025-01-01T00:00:00Z",
};

const request: ServiceRequestRead = {
  id: "00000000-0000-0000-0000-000000000101",
  description: "The kitchen tap is leaking.",
  status: "pending",
  created_at: "2025-04-03T10:00:00Z",
  updated_at: "2025-04-03T10:00:00Z",
  images: [],
  has_audio: false,
};

const history: RequestStatusHistoryRead[] = [
  {
    id: "00000000-0000-0000-0000-000000000202",
    request_id: request.id,
    previous_status: "pending",
    new_status: "accepted",
    changed_by_user_id: "00000000-0000-0000-0000-000000000303",
    created_at: "2025-04-04T10:00:00Z",
  },
  {
    id: "00000000-0000-0000-0000-000000000201",
    request_id: request.id,
    previous_status: null,
    new_status: "pending",
    changed_by_user_id: user.id,
    created_at: "2025-04-03T10:00:00Z",
  },
];

const review: ProfessionalReviewRead = {
  id: "00000000-0000-0000-0000-000000000404",
  rating: 5,
  comment: "Arrived on time.",
  created_at: "2025-04-05T10:00:00Z",
};

function renderDashboard() {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <MemoryRouter initialEntries={["/customer"]}>
          <CustomerDashboardPage />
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

describe("customer dashboard", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(restoreSession).mockResolvedValue(user);
    vi.mocked(getMyCustomerProfileApiV1CustomersMeGet).mockResolvedValue({
      id: "00000000-0000-0000-0000-000000000011",
      user_id: user.id,
      email: user.email,
      full_name: "Test Customer",
      phone_number: "555-0100",
      address: "100 Test Street",
      city: "Test City",
      created_at: "2025-01-01T00:00:00Z",
      updated_at: "2025-01-01T00:00:00Z",
    });
    vi.mocked(myServiceRequestsApiV1RequestsMyGet).mockResolvedValue([]);
    vi.mocked(createServiceRequestApiV1RequestsPost).mockResolvedValue(request);
    vi.mocked(
      confirmServiceRequestCompletionApiV1RequestsRequestIdConfirmCompletionPost,
    ).mockResolvedValue({ ...request, status: "completed" });
    vi.mocked(getServiceRequestApiV1RequestsRequestIdGet).mockResolvedValue(
      request,
    );
    vi.mocked(
      getReviewForServiceRequestApiV1RequestsRequestIdReviewGet,
    ).mockResolvedValue(null);
    vi.mocked(
      reviewCompletedServiceRequestApiV1RequestsRequestIdReviewPost,
    ).mockResolvedValue(review);
    vi.mocked(
      getServiceRequestHistoryApiV1RequestsRequestIdHistoryGet,
    ).mockResolvedValue([]);
  });

  it("renders the customer profile summary and marketplace links", async () => {
    renderDashboard();

    expect(await screen.findByText("No requests yet")).toBeInTheDocument();
    expect(screen.getAllByText("customer@example.com").length).toBeGreaterThan(0);
    expect(screen.getByText("Test Customer")).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: "Discover professionals" }),
    ).toHaveAttribute("href", "/customer/marketplace");
    expect(getMyCustomerProfileApiV1CustomersMeGet).toHaveBeenCalledOnce();
    expect(myServiceRequestsApiV1RequestsMyGet).toHaveBeenCalledOnce();
  });

  it("lists real service requests with their backend status", async () => {
    vi.mocked(myServiceRequestsApiV1RequestsMyGet).mockResolvedValue([
      request,
    ]);
    renderDashboard();

    expect(
      await screen.findByText("The kitchen tap is leaking."),
    ).toBeInTheDocument();
    expect(screen.getByText("Pending")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "View details" })).toBeEnabled();
  });

  it("reuses a completed request description for rebooking", async () => {
    vi.mocked(myServiceRequestsApiV1RequestsMyGet).mockResolvedValue([
      { ...request, status: "completed" },
    ]);
    renderDashboard();

    fireEvent.click(
      await screen.findByRole("button", { name: "Request this service again" }),
    );
    expect(screen.getByLabelText("Describe what needs fixing")).toHaveValue(
      request.description,
    );
  });

  it("loads request details and shows history in chronological order", async () => {
    vi.mocked(myServiceRequestsApiV1RequestsMyGet).mockResolvedValue([
      request,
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
      timelineText.indexOf("Pending → Accepted"),
    );
    expect(getServiceRequestApiV1RequestsRequestIdGet).toHaveBeenCalledWith(
      request.id,
    );
    expect(
      getServiceRequestHistoryApiV1RequestsRequestIdHistoryGet,
    ).toHaveBeenCalledWith(request.id);
  });

  it("confirms submitted completion and refreshes the request status", async () => {
    const submittedRequest: ServiceRequestRead = {
      ...request,
      status: "completion_submitted",
    };
    const completedRequest: ServiceRequestRead = {
      ...request,
      status: "completed",
    };
    vi.mocked(myServiceRequestsApiV1RequestsMyGet)
      .mockResolvedValueOnce([submittedRequest])
      .mockResolvedValue([completedRequest]);
    vi.mocked(getServiceRequestApiV1RequestsRequestIdGet)
      .mockResolvedValueOnce(submittedRequest)
      .mockResolvedValue(completedRequest);
    vi.mocked(
      confirmServiceRequestCompletionApiV1RequestsRequestIdConfirmCompletionPost,
    ).mockResolvedValue(completedRequest);
    renderDashboard();

    fireEvent.click(await screen.findByRole("button", { name: "View details" }));
    fireEvent.click(
      await screen.findByRole("button", { name: "Confirm completion" }),
    );

    expect(await screen.findByText("Completion confirmed.")).toBeInTheDocument();
    expect(
      confirmServiceRequestCompletionApiV1RequestsRequestIdConfirmCompletionPost,
    ).toHaveBeenCalledWith(request.id);
    expect(await screen.findAllByText("Completed")).not.toHaveLength(0);
    await waitFor(() => {
      expect(myServiceRequestsApiV1RequestsMyGet).toHaveBeenCalledTimes(2);
      expect(getServiceRequestHistoryApiV1RequestsRequestIdHistoryGet).toHaveBeenCalledTimes(2);
    });
  });

  it("does not offer confirmation before completion is submitted", async () => {
    vi.mocked(myServiceRequestsApiV1RequestsMyGet).mockResolvedValue([request]);
    renderDashboard();

    fireEvent.click(await screen.findByRole("button", { name: "View details" }));

    expect(
      await screen.findByRole("heading", { name: "Your service request" }),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Confirm completion" }),
    ).not.toBeInTheDocument();
    expect(
      confirmServiceRequestCompletionApiV1RequestsRequestIdConfirmCompletionPost,
    ).not.toHaveBeenCalled();
  });

  it("allows a customer to review a completed assigned request once", async () => {
    const completedRequest: ServiceRequestRead = {
      ...request,
      status: "completed",
      worker: {
        id: "00000000-0000-0000-0000-000000000303",
        full_name: "Test Worker",
      },
    };
    vi.mocked(myServiceRequestsApiV1RequestsMyGet).mockResolvedValue([
      completedRequest,
    ]);
    vi.mocked(getServiceRequestApiV1RequestsRequestIdGet).mockResolvedValue(
      completedRequest,
    );
    vi.mocked(
      getReviewForServiceRequestApiV1RequestsRequestIdReviewGet,
    )
      .mockResolvedValueOnce(null)
      .mockResolvedValue(review);
    renderDashboard();

    fireEvent.click(await screen.findByRole("button", { name: "View details" }));
    fireEvent.change(await screen.findByLabelText("Rating"), {
      target: { value: "4" },
    });
    fireEvent.change(screen.getByLabelText("Comment (optional)"), {
      target: { value: "Good work." },
    });
    fireEvent.click(screen.getByRole("button", { name: "Submit review" }));

    await waitFor(() =>
      expect(
        reviewCompletedServiceRequestApiV1RequestsRequestIdReviewPost,
      ).toHaveBeenCalledWith(request.id, {
        rating: 4,
        comment: "Good work.",
      }),
    );
    expect(
      await screen.findByText("You rated this professional 5 out of 5."),
    ).toBeInTheDocument();
  });

  it("shows a safe error when completion confirmation is forbidden", async () => {
    vi.mocked(myServiceRequestsApiV1RequestsMyGet).mockResolvedValue([
      { ...request, status: "completion_submitted" },
    ]);
    vi.mocked(getServiceRequestApiV1RequestsRequestIdGet).mockResolvedValue({
      ...request,
      status: "completion_submitted",
    });
    vi.mocked(
      confirmServiceRequestCompletionApiV1RequestsRequestIdConfirmCompletionPost,
    ).mockRejectedValue(apiError(403));
    renderDashboard();

    fireEvent.click(await screen.findByRole("button", { name: "View details" }));
    fireEvent.click(
      await screen.findByRole("button", { name: "Confirm completion" }),
    );

    expect(
      await screen.findByText(
        "You don’t have permission to access this information.",
      ),
    ).toBeInTheDocument();
    expect(screen.queryByText("private server detail")).not.toBeInTheDocument();
  });

  it("submits a multipart-contract payload through the generated API function", async () => {
    renderDashboard();
    const image = new File(["image bytes"], "tap.png", { type: "image/png" });
    const audio = new File(["audio bytes"], "issue.mp3", {
      type: "audio/mpeg",
    });

    fireEvent.change(await screen.findByLabelText("Describe what needs fixing"), {
      target: { value: "  The kitchen tap is leaking.  " },
    });
    fireEvent.change(screen.getByLabelText("Images (optional)"), {
      target: { files: [image] },
    });
    fireEvent.change(screen.getByLabelText("Audio (optional)"), {
      target: { files: [audio] },
    });
    fireEvent.submit(
      screen.getByRole("form", { name: "Create a service request" }),
    );

    expect(
      await screen.findByText("Your request was created with status Pending."),
    ).toBeInTheDocument();
    expect(createServiceRequestApiV1RequestsPost).toHaveBeenCalledWith({
      description: "The kitchen tap is leaking.",
      images: [image],
      audio,
    });
  });

  it("rejects unsupported attachment types without calling the API", async () => {
    renderDashboard();
    const invalidFile = new File(["text"], "notes.txt", {
      type: "text/plain",
    });

    fireEvent.change(await screen.findByLabelText("Describe what needs fixing"), {
      target: { value: "Please repair this." },
    });
    fireEvent.change(screen.getByLabelText("Images (optional)"), {
      target: { files: [invalidFile] },
    });
    fireEvent.submit(
      screen.getByRole("form", { name: "Create a service request" }),
    );

    expect(
      await screen.findByText(
        "Images must be GIF, JPEG, PNG, or WebP files with a matching file type.",
      ),
    ).toBeInTheDocument();
    expect(createServiceRequestApiV1RequestsPost).not.toHaveBeenCalled();
  });

  it("shows a safe request-list error and retries the query", async () => {
    vi.mocked(myServiceRequestsApiV1RequestsMyGet)
      .mockRejectedValueOnce(apiError(503))
      .mockResolvedValueOnce([request]);
    renderDashboard();

    expect(
      await screen.findByText(
        "SmartFix is temporarily unavailable. Please try again shortly.",
      ),
    ).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Retry" }));

    expect(
      await screen.findByText("The kitchen tap is leaking."),
    ).toBeInTheDocument();
    await waitFor(() => {
      expect(myServiceRequestsApiV1RequestsMyGet).toHaveBeenCalledTimes(2);
    });
  });
});
