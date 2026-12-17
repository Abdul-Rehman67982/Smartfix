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
  CustomerAddressRead,
  ProfessionalListing,
  ServiceCategoryRead,
} from "../../../api/generated/models";
import {
  discoverProfessionalsApiV1MarketplaceProfessionalsGet,
  listMarketplaceCategoriesApiV1MarketplaceCategoriesGet,
} from "../../../api/generated/customer-marketplace/customer-marketplace";
import { listMyCustomerAddressesApiV1CustomersMeAddressesGet } from "../../../api/generated/customers/customers";
import CustomerMarketplacePage from "./CustomerMarketplacePage";

vi.mock(
  "../../../api/generated/customer-marketplace/customer-marketplace",
  () => ({
    discoverProfessionalsApiV1MarketplaceProfessionalsGet: vi.fn(),
    listMarketplaceCategoriesApiV1MarketplaceCategoriesGet: vi.fn(),
  }),
);
vi.mock("../../../api/generated/customers/customers", () => ({
  listMyCustomerAddressesApiV1CustomersMeAddressesGet: vi.fn(),
}));
vi.mock("../components/ProfessionalMap", () => ({
  default: () => <div>Interactive professional map</div>,
}));

const address: CustomerAddressRead = {
  id: "00000000-0000-0000-0000-000000000001",
  customer_id: "00000000-0000-0000-0000-000000000010",
  label: "Home",
  address: "100 Test Street",
  city: "Test City",
  latitude: 24.86,
  longitude: 67.01,
  is_default: true,
  created_at: "2025-01-01T00:00:00Z",
  updated_at: "2025-01-01T00:00:00Z",
};

const category: ServiceCategoryRead = {
  id: "00000000-0000-0000-0000-000000000020",
  parent_id: null,
  slug: "plumbing",
  name: "Plumbing",
  description: "Water systems",
  sort_order: 1,
};

const subcategory: ServiceCategoryRead = {
  ...category,
  id: "00000000-0000-0000-0000-000000000021",
  parent_id: category.id,
  slug: "leak-repair",
  name: "Leak repair",
  sort_order: 2,
};

const professional: ProfessionalListing = {
  id: "00000000-0000-0000-0000-000000000030",
  display_name: "Test Plumbing",
  provider_type: "shop",
  business_name: "Test Plumbing",
  profile_image_url: null,
  is_professionally_verified: false,
  bio: "Repairs and installation.",
  experience_years: 5,
  skills: ["plumbing"],
  service_areas: ["Test City"],
  location_city: "Test City",
  approximate_latitude: 24.86,
  approximate_longitude: 67.01,
  is_available: true,
  distance_km: 0,
  rating: 4.8,
  review_count: 7,
  min_price_minor: 125000,
  currency: "PKR",
};

function renderMarketplace() {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={["/customer/marketplace"]}>
        <CustomerMarketplacePage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("customer marketplace", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(listMarketplaceCategoriesApiV1MarketplaceCategoriesGet).mockResolvedValue([
      category,
      subcategory,
    ]);
    vi.mocked(listMyCustomerAddressesApiV1CustomersMeAddressesGet).mockResolvedValue([
      address,
    ]);
    vi.mocked(discoverProfessionalsApiV1MarketplaceProfessionalsGet).mockResolvedValue({
      items: [professional],
      total: 1,
      page: 1,
      page_size: 12,
    });
  });

  it("uses the saved default location and renders real professional details", async () => {
    renderMarketplace();

    await waitFor(() => {
      expect(screen.getByLabelText("City or service area")).toHaveValue("Test City");
    });
    expect(await screen.findByText("Test Plumbing")).toBeInTheDocument();
    expect(screen.getByText("4.8 / 5")).toBeInTheDocument();
    expect(screen.getByText(/1,250/)).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: "View profile" }),
    ).toHaveAttribute(
      "href",
      `/customer/professionals/${professional.id}`,
    );
    await waitFor(() => {
      expect(
        discoverProfessionalsApiV1MarketplaceProfessionalsGet,
      ).toHaveBeenCalledWith(
        expect.objectContaining({
          city: "Test City",
          latitude: 24.86,
          longitude: 67.01,
        }),
      );
    });
  });

  it("filters by service text and switches between list and map views", async () => {
    renderMarketplace();

    const search = await screen.findByRole("searchbox", {
      name: /search by professional, service, or category/i,
    });
    fireEvent.change(search, { target: { value: "faucet repair" } });
    await waitFor(() => {
      expect(
        discoverProfessionalsApiV1MarketplaceProfessionalsGet,
      ).toHaveBeenLastCalledWith(
        expect.objectContaining({ q: "faucet repair" }),
      );
    });

    fireEvent.click(screen.getByRole("button", { name: "Map" }));
    expect(await screen.findByText("Interactive professional map")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "List" }));
    expect(await screen.findByText("Test Plumbing")).toBeInTheDocument();
  });

  it("shows a real empty state when no professionals match", async () => {
    vi.mocked(discoverProfessionalsApiV1MarketplaceProfessionalsGet).mockResolvedValue({
      items: [],
      total: 0,
      page: 1,
      page_size: 12,
    });
    renderMarketplace();

    await waitFor(() => {
      expect(screen.getByLabelText("City or service area")).toHaveValue("Test City");
    });
    expect(
      await screen.findByText("No professionals match these filters"),
    ).toBeInTheDocument();
    expect(screen.queryByText("Test Plumbing")).not.toBeInTheDocument();
  });
});
