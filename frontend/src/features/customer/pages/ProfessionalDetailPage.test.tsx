import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type {
  CustomerAddressRead,
  ProfessionalDetail,
  ServiceRequestRead,
} from "../../../api/generated/models";
import {
  listMyCustomerAddressesApiV1CustomersMeAddressesGet,
} from "../../../api/generated/customers/customers";
import {
  createServiceRequestApiV1RequestsPost,
} from "../../../api/generated/service-requests/service-requests";
import {
  getProfessionalDetailApiV1MarketplaceProfessionalsWorkerIdGet,
} from "../../../api/generated/customer-marketplace/customer-marketplace";
import ProfessionalDetailPage from "./ProfessionalDetailPage";

vi.mock("../../../api/generated/customers/customers", () => ({
  listMyCustomerAddressesApiV1CustomersMeAddressesGet: vi.fn(),
}));
vi.mock("../../../api/generated/service-requests/service-requests", () => ({
  createServiceRequestApiV1RequestsPost: vi.fn(),
}));
vi.mock(
  "../../../api/generated/customer-marketplace/customer-marketplace",
  () => ({
    getProfessionalDetailApiV1MarketplaceProfessionalsWorkerIdGet: vi.fn(),
  }),
);

const service = {
  id: "00000000-0000-0000-0000-000000000101",
  category_id: "00000000-0000-0000-0000-000000000102",
  category_name: "Plumbing",
  category_slug: "plumbing",
  title: "Faucet repair",
  description: "Repair a leaking faucet.",
  price_minor: 25000,
  currency: "PKR",
  duration_minutes: 60,
};

const professional: ProfessionalDetail = {
  id: "00000000-0000-0000-0000-000000000201",
  display_name: "Verified Technician",
  provider_type: "individual",
  business_name: null,
  profile_image_url: null,
  is_professionally_verified: true,
  bio: "Experienced household professional.",
  experience_years: 5,
  skills: ["plumbing"],
  service_areas: ["Test City"],
  location_city: "Test City",
  approximate_latitude: 24.86,
  approximate_longitude: 67.01,
  is_available: true,
  distance_km: 1.2,
  rating: 4.9,
  review_count: 12,
  min_price_minor: 25000,
  currency: "PKR",
  services: [service],
  portfolio: [],
  reviews: [],
};

const address: CustomerAddressRead = {
  id: "00000000-0000-0000-0000-000000000301",
  customer_id: "00000000-0000-0000-0000-000000000302",
  label: "Home",
  address: "100 Test Street",
  city: "Test City",
  latitude: 24.86,
  longitude: 67.01,
  is_default: true,
  created_at: "2025-01-01T00:00:00Z",
  updated_at: "2025-01-01T00:00:00Z",
};

const request: ServiceRequestRead = {
  id: "00000000-0000-0000-0000-000000000401",
  description: "Repair the kitchen faucet.",
  status: "pending",
  created_at: "2025-01-01T00:00:00Z",
  updated_at: "2025-01-01T00:00:00Z",
  images: [],
  has_audio: false,
};

function renderPage() {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[`/customer/professionals/${professional.id}`]}>
        <Routes>
          <Route
            path="/customer/professionals/:professionalId"
            element={<ProfessionalDetailPage />}
          />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("professional direct booking", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.stubGlobal("crypto", {
      randomUUID: () => "00000000-0000-0000-0000-000000000999",
    });
    vi.mocked(
      getProfessionalDetailApiV1MarketplaceProfessionalsWorkerIdGet,
    ).mockResolvedValue(professional);
    vi.mocked(
      listMyCustomerAddressesApiV1CustomersMeAddressesGet,
    ).mockResolvedValue([address]);
    vi.mocked(createServiceRequestApiV1RequestsPost).mockResolvedValue(request);
  });

  it("sends a request with the exact professional, selected service and saved address", async () => {
    renderPage();

    expect(await screen.findByText("Verified professional")).toBeInTheDocument();
    expect(
      await screen.findByRole("heading", { name: "Book Verified Technician" }),
    ).toBeInTheDocument();
    expect(await screen.findByRole("option", { name: /Faucet repair/ })).toBeInTheDocument();
    await screen.findByRole("option", { name: /Home — 100 Test Street/ });

    fireEvent.change(screen.getByLabelText("Describe what needs fixing"), {
      target: { value: "Repair the kitchen faucet." },
    });
    fireEvent.click(screen.getByRole("button", { name: "Submit request" }));

    await waitFor(() => {
      expect(createServiceRequestApiV1RequestsPost).toHaveBeenCalledOnce();
    });
    const [payload, options] = vi.mocked(
      createServiceRequestApiV1RequestsPost,
    ).mock.calls[0];
    expect(payload).toMatchObject({
      description: "Repair the kitchen faucet.",
      requested_professional_id: professional.id,
      service_id: service.id,
      address_id: address.id,
    });
    expect(options).toMatchObject({
      headers: { "Idempotency-Key": "00000000-0000-0000-0000-000000000999" },
    });
    expect(
      await screen.findByRole("link", { name: "View your requests" }),
    ).toHaveAttribute("href", "/customer");
  });
});
