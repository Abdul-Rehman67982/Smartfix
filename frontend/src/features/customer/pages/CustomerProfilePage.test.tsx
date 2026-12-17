import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type {
  CustomerAddressRead,
  CustomerRead,
} from "../../../api/generated/models";
import {
  createMyCustomerAddressApiV1CustomersMeAddressesPost,
  deleteMyCustomerAddressApiV1CustomersMeAddressesAddressIdDelete,
  getMyCustomerProfileApiV1CustomersMeGet,
  listMyCustomerAddressesApiV1CustomersMeAddressesGet,
  patchMyCustomerAddressApiV1CustomersMeAddressesAddressIdPatch,
  patchMyCustomerProfileApiV1CustomersMePatch,
} from "../../../api/generated/customers/customers";
import CustomerProfilePage from "./CustomerProfilePage";

vi.mock("../../../api/generated/customers/customers", () => ({
  createMyCustomerAddressApiV1CustomersMeAddressesPost: vi.fn(),
  deleteMyCustomerAddressApiV1CustomersMeAddressesAddressIdDelete: vi.fn(),
  getMyCustomerProfileApiV1CustomersMeGet: vi.fn(),
  listMyCustomerAddressesApiV1CustomersMeAddressesGet: vi.fn(),
  patchMyCustomerAddressApiV1CustomersMeAddressesAddressIdPatch: vi.fn(),
  patchMyCustomerProfileApiV1CustomersMePatch: vi.fn(),
}));

const profile: CustomerRead = {
  id: "00000000-0000-0000-0000-000000000001",
  user_id: "00000000-0000-0000-0000-000000000002",
  email: "customer@example.com",
  full_name: "Test Customer",
  phone_number: "555-0100",
  address: "100 Test Street",
  city: "Test City",
  created_at: "2025-01-01T00:00:00Z",
  updated_at: "2025-01-01T00:00:00Z",
};

const address: CustomerAddressRead = {
  id: "00000000-0000-0000-0000-000000000003",
  customer_id: profile.id,
  label: "Home",
  address: profile.address,
  city: profile.city,
  latitude: null,
  longitude: null,
  is_default: true,
  created_at: "2025-01-01T00:00:00Z",
  updated_at: "2025-01-01T00:00:00Z",
};

const officeAddress: CustomerAddressRead = {
  ...address,
  id: "00000000-0000-0000-0000-000000000004",
  label: "Office",
  address: "22 Market Street",
  is_default: false,
};

function renderProfile() {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <CustomerProfilePage />
    </QueryClientProvider>,
  );
}

describe("customer profile and addresses", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(getMyCustomerProfileApiV1CustomersMeGet).mockResolvedValue(profile);
    vi.mocked(listMyCustomerAddressesApiV1CustomersMeAddressesGet).mockResolvedValue([
      address,
      officeAddress,
    ]);
    vi.mocked(patchMyCustomerProfileApiV1CustomersMePatch).mockResolvedValue({
      ...profile,
      full_name: "Updated Customer",
    });
    vi.mocked(patchMyCustomerAddressApiV1CustomersMeAddressesAddressIdPatch).mockResolvedValue({
      ...address,
      is_default: true,
    });
    vi.mocked(createMyCustomerAddressApiV1CustomersMeAddressesPost).mockResolvedValue({
      ...address,
      id: "00000000-0000-0000-0000-000000000004",
      label: "Office",
      is_default: false,
    });
    vi.mocked(deleteMyCustomerAddressApiV1CustomersMeAddressesAddressIdDelete).mockResolvedValue(
      undefined,
    );
  });

  it("edits customer contact details through the self-profile API", async () => {
    renderProfile();

    const nameInput = await screen.findByLabelText("Full name");
    fireEvent.change(nameInput, { target: { value: "Updated Customer" } });
    fireEvent.click(screen.getByRole("button", { name: "Save contact details" }));

    await waitFor(() => {
      expect(patchMyCustomerProfileApiV1CustomersMePatch).toHaveBeenCalledWith({
        full_name: "Updated Customer",
        phone_number: "555-0100",
      });
    });
    expect(await screen.findByText("Your profile has been saved.")).toBeInTheDocument();
  });

  it("can select a default address and save another real address", async () => {
    renderProfile();

    fireEvent.click(
      await screen.findByRole("button", { name: "Set as default" }),
    );
    await waitFor(() => {
      expect(
        patchMyCustomerAddressApiV1CustomersMeAddressesAddressIdPatch,
      ).toHaveBeenCalledWith(officeAddress.id, { is_default: true });
    });

    fireEvent.change(screen.getByLabelText("Address label"), {
      target: { value: "Office" },
    });
    fireEvent.change(screen.getByLabelText("City"), {
      target: { value: "New City" },
    });
    fireEvent.change(screen.getByLabelText("Street address"), {
      target: { value: "22 Market Street" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save address" }));

    await waitFor(() => {
      expect(createMyCustomerAddressApiV1CustomersMeAddressesPost).toHaveBeenCalledWith({
        label: "Office",
        address: "22 Market Street",
        city: "New City",
        is_default: false,
      });
    });
  });
});
