import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState, type FormEvent } from "react";

import type {
  CustomerAddressCreate,
  CustomerAddressRead,
  CustomerRead,
  CustomerSelfPatch,
} from "../../../api/generated/models";
import {
  createMyCustomerAddressApiV1CustomersMeAddressesPost,
  deleteMyCustomerAddressApiV1CustomersMeAddressesAddressIdDelete,
  getMyCustomerProfileApiV1CustomersMeGet,
  listMyCustomerAddressesApiV1CustomersMeAddressesGet,
  patchMyCustomerAddressApiV1CustomersMeAddressesAddressIdPatch,
  patchMyCustomerProfileApiV1CustomersMePatch,
} from "../../../api/generated/customers/customers";
import ErrorState from "../../../components/common/ErrorState";
import LoadingState from "../../../components/common/LoadingState";
import {
  customerAddressesQueryKey,
  customerProfileQueryKey,
  getMarketplaceErrorMessage,
} from "../marketplace-utils";

interface AddressFormState {
  label: string;
  address: string;
  city: string;
  latitude: string;
  longitude: string;
}

const emptyAddress: AddressFormState = {
  label: "",
  address: "",
  city: "",
  latitude: "",
  longitude: "",
};

export default function CustomerProfilePage() {
  const queryClient = useQueryClient();
  const [profileValues, setProfileValues] = useState<CustomerSelfPatch>({
    full_name: "",
    phone_number: "",
  });
  const [addressValues, setAddressValues] = useState(emptyAddress);
  const [formError, setFormError] = useState<string | null>(null);
  const [formMessage, setFormMessage] = useState<string | null>(null);
  const [locationMessage, setLocationMessage] = useState<string | null>(null);

  const profileQuery = useQuery({
    queryKey: customerProfileQueryKey,
    queryFn: getMyCustomerProfileApiV1CustomersMeGet,
  });
  const addressesQuery = useQuery({
    queryKey: customerAddressesQueryKey,
    queryFn: listMyCustomerAddressesApiV1CustomersMeAddressesGet,
  });

  useEffect(() => {
    if (profileQuery.data) {
      setProfileValues({
        full_name: profileQuery.data.full_name,
        phone_number: profileQuery.data.phone_number,
      });
      setAddressValues((current) => ({
        ...current,
        city: current.city || profileQuery.data.city,
      }));
    }
  }, [profileQuery.data]);

  const updateProfile = useMutation({
    mutationFn: (payload: CustomerSelfPatch) =>
      patchMyCustomerProfileApiV1CustomersMePatch(payload),
    onSuccess: async (profile) => {
      queryClient.setQueryData<CustomerRead>(customerProfileQueryKey, profile);
      await queryClient.invalidateQueries({
        queryKey: customerAddressesQueryKey,
      });
      setFormMessage("Your profile has been saved.");
      setFormError(null);
    },
  });
  const createAddress = useMutation({
    mutationFn: (payload: CustomerAddressCreate) =>
      createMyCustomerAddressApiV1CustomersMeAddressesPost(payload),
    onSuccess: async () => {
      await queryClient.invalidateQueries({
        queryKey: customerAddressesQueryKey,
      });
      setAddressValues(emptyAddress);
      setFormMessage("Address saved.");
      setFormError(null);
    },
  });
  const setDefaultAddress = useMutation({
    mutationFn: (addressId: string) =>
      patchMyCustomerAddressApiV1CustomersMeAddressesAddressIdPatch(
        addressId,
        { is_default: true },
      ),
    onSuccess: async () => {
      await queryClient.invalidateQueries({
        queryKey: customerAddressesQueryKey,
      });
      setFormMessage("Default address updated.");
      setFormError(null);
    },
  });
  const deleteAddress = useMutation({
    mutationFn: (addressId: string) =>
      deleteMyCustomerAddressApiV1CustomersMeAddressesAddressIdDelete(
        addressId,
      ),
    onSuccess: async () => {
      await queryClient.invalidateQueries({
        queryKey: customerAddressesQueryKey,
      });
      setFormMessage("Address removed.");
      setFormError(null);
    },
  });

  function handleProfileSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fullName = profileValues.full_name?.trim();
    const phoneNumber = profileValues.phone_number?.trim();
    if (!fullName || !phoneNumber) {
      setFormError("Enter your name and phone number.");
      return;
    }
    setFormMessage(null);
    setFormError(null);
    updateProfile.mutate({ full_name: fullName, phone_number: phoneNumber });
  }

  function handleAddressSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const latitude = addressValues.latitude.trim();
    const longitude = addressValues.longitude.trim();
    if (Boolean(latitude) !== Boolean(longitude)) {
      setFormError("Enter both location coordinates or leave both blank.");
      return;
    }
    const payload: CustomerAddressCreate = {
      label: addressValues.label.trim(),
      address: addressValues.address.trim(),
      city: addressValues.city.trim(),
      is_default: (addressesQuery.data?.length ?? 0) === 0,
    };
    if (latitude && longitude) {
      const parsedLatitude = Number(latitude);
      const parsedLongitude = Number(longitude);
      if (
        !Number.isFinite(parsedLatitude) ||
        !Number.isFinite(parsedLongitude) ||
        parsedLatitude < -90 ||
        parsedLatitude > 90 ||
        parsedLongitude < -180 ||
        parsedLongitude > 180
      ) {
        setFormError("Enter valid latitude and longitude coordinates.");
        return;
      }
      payload.latitude = parsedLatitude;
      payload.longitude = parsedLongitude;
    }
    if (!payload.label || !payload.address || !payload.city) {
      setFormError("Complete the address label, street address, and city.");
      return;
    }
    setFormMessage(null);
    setFormError(null);
    createAddress.mutate(payload);
  }

  function detectLocation() {
    setLocationMessage(null);
    if (!navigator.geolocation) {
      setLocationMessage("Location detection is not supported by this browser.");
      return;
    }
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => {
        setAddressValues((current) => ({
          ...current,
          latitude: coords.latitude.toFixed(6),
          longitude: coords.longitude.toFixed(6),
        }));
        setLocationMessage(
          "Coordinates added. Enter the matching street address and city.",
        );
      },
      () => {
        setLocationMessage(
          "Location access was unavailable. Enter coordinates manually or continue without them.",
        );
      },
      { enableHighAccuracy: true, timeout: 10_000, maximumAge: 60_000 },
    );
  }

  function removeAddress(address: CustomerAddressRead) {
    if (window.confirm(`Remove the ${address.label} address?`)) {
      deleteAddress.mutate(address.id);
    }
  }

  if (profileQuery.isPending || addressesQuery.isPending) {
    return <LoadingState label="Loading your profile and saved addresses" />;
  }

  if (profileQuery.isError) {
    return (
      <ErrorState
        title="Your profile couldn’t be loaded"
        message={getMarketplaceErrorMessage(profileQuery.error)}
      />
    );
  }

  return (
    <div className="space-y-7">
      <header>
        <p className="text-sm font-semibold text-green-800">Account settings</p>
        <h1 className="mt-1 text-3xl font-bold tracking-tight text-gray-950">
          Your profile and addresses
        </h1>
        <p className="mt-2 max-w-2xl text-sm leading-6 text-gray-600">
          Keep your contact details and service locations up to date. Saved
          coordinates are used only to calculate nearby professionals.
        </p>
      </header>

      {formError && (
        <p className="rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-800" role="alert">
          {formError}
        </p>
      )}
      {formMessage && (
        <p className="rounded-xl border border-green-200 bg-green-50 p-3 text-sm text-green-900" role="status">
          {formMessage}
        </p>
      )}

      <section className="rounded-2xl border border-gray-200 bg-white p-5 shadow-sm sm:p-7">
        <h2 className="text-xl font-bold text-gray-950">Contact details</h2>
        <p className="mt-1 text-sm text-gray-600">
          Account email: {profileQuery.data.email}. Email changes use the
          verification flow.
        </p>
        <form className="mt-5 grid gap-4 sm:grid-cols-2" onSubmit={handleProfileSubmit}>
          <label className="text-sm font-medium text-gray-800">
            Full name
            <input
              className="mt-1 block w-full rounded-lg border border-gray-300 px-3 py-2"
              maxLength={200}
              onChange={(event) => {
                const fullName = event.currentTarget.value;
                setProfileValues((current) => ({
                  ...current,
                  full_name: fullName,
                }));
              }}
              required
              value={profileValues.full_name ?? ""}
            />
          </label>
          <label className="text-sm font-medium text-gray-800">
            Phone number
            <input
              className="mt-1 block w-full rounded-lg border border-gray-300 px-3 py-2"
              maxLength={32}
              onChange={(event) => {
                const phoneNumber = event.currentTarget.value;
                setProfileValues((current) => ({
                  ...current,
                  phone_number: phoneNumber,
                }));
              }}
              required
              value={profileValues.phone_number ?? ""}
            />
          </label>
          <button
            className="w-fit rounded-xl bg-gray-950 px-4 py-2.5 text-sm font-semibold text-white hover:bg-gray-800 disabled:opacity-60 sm:col-span-2"
            disabled={updateProfile.isPending}
            type="submit"
          >
            {updateProfile.isPending ? "Saving…" : "Save contact details"}
          </button>
        </form>
        {updateProfile.isError && (
          <p className="mt-3 text-sm text-red-700" role="alert">
            {getMarketplaceErrorMessage(updateProfile.error)}
          </p>
        )}
      </section>

      <section className="rounded-2xl border border-gray-200 bg-white p-5 shadow-sm sm:p-7">
        <div>
          <h2 className="text-xl font-bold text-gray-950">Saved addresses</h2>
          <p className="mt-1 text-sm text-gray-600">
            Choose one default address. Add coordinates to enable distance
            sorting and map results.
          </p>
        </div>
        {addressesQuery.isError ? (
          <div className="mt-5 space-y-3">
            <ErrorState
              title="Saved addresses couldn’t be loaded"
              message={getMarketplaceErrorMessage(addressesQuery.error)}
            />
            <button
              className="rounded-lg border border-gray-300 px-4 py-2 text-sm font-semibold"
              onClick={() => void addressesQuery.refetch()}
              type="button"
            >
              Retry
            </button>
          </div>
        ) : (
          <ul className="mt-5 divide-y divide-gray-100">
            {(addressesQuery.data ?? []).map((address) => (
              <li
                className="flex flex-col justify-between gap-3 py-4 sm:flex-row sm:items-center"
                key={address.id}
              >
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="font-semibold text-gray-950">{address.label}</h3>
                    {address.is_default && (
                      <span className="rounded-full bg-green-50 px-2.5 py-1 text-xs font-semibold text-green-800">
                        Default
                      </span>
                    )}
                  </div>
                  <p className="mt-1 text-sm text-gray-700">
                    {address.address}, {address.city}
                  </p>
                  {address.latitude !== null && address.longitude !== null && (
                    <p className="mt-1 text-xs text-gray-500">
                      Location saved
                    </p>
                  )}
                </div>
                <div className="flex gap-2">
                  {!address.is_default && (
                    <button
                      className="rounded-lg border border-gray-300 px-3 py-2 text-sm font-semibold text-gray-800 hover:bg-gray-50 disabled:opacity-60"
                      disabled={setDefaultAddress.isPending}
                      onClick={() => setDefaultAddress.mutate(address.id)}
                      type="button"
                    >
                      Set as default
                    </button>
                  )}
                  <button
                    className="rounded-lg border border-red-200 px-3 py-2 text-sm font-semibold text-red-700 hover:bg-red-50 disabled:opacity-60"
                    disabled={deleteAddress.isPending}
                    onClick={() => removeAddress(address)}
                    type="button"
                  >
                    Remove
                  </button>
                </div>
              </li>
            ))}
            {addressesQuery.data?.length === 0 && (
              <li className="py-4 text-sm text-gray-600">
                No saved addresses yet. Add one below.
              </li>
            )}
          </ul>
        )}

        <form className="mt-5 grid gap-4 border-t border-gray-200 pt-5 sm:grid-cols-2" onSubmit={handleAddressSubmit}>
          <h3 className="text-base font-semibold text-gray-950 sm:col-span-2">
            Add an address
          </h3>
          <label className="text-sm font-medium text-gray-800">
            Address label
            <input
              className="mt-1 block w-full rounded-lg border border-gray-300 px-3 py-2"
              maxLength={80}
              onChange={(event) => {
                const label = event.currentTarget.value;
                setAddressValues((current) => ({
                  ...current,
                  label,
                }));
              }}
              placeholder="Home, Office"
              required
              value={addressValues.label}
            />
          </label>
          <label className="text-sm font-medium text-gray-800">
            City
            <input
              className="mt-1 block w-full rounded-lg border border-gray-300 px-3 py-2"
              maxLength={120}
              onChange={(event) => {
                const city = event.currentTarget.value;
                setAddressValues((current) => ({
                  ...current,
                  city,
                }));
              }}
              required
              value={addressValues.city}
            />
          </label>
          <label className="text-sm font-medium text-gray-800 sm:col-span-2">
            Street address
            <input
              className="mt-1 block w-full rounded-lg border border-gray-300 px-3 py-2"
              maxLength={2000}
              onChange={(event) => {
                const address = event.currentTarget.value;
                setAddressValues((current) => ({
                  ...current,
                  address,
                }));
              }}
              required
              value={addressValues.address}
            />
          </label>
          <label className="text-sm font-medium text-gray-800">
            Latitude (optional)
            <input
              className="mt-1 block w-full rounded-lg border border-gray-300 px-3 py-2"
              inputMode="decimal"
              onChange={(event) => {
                const latitude = event.currentTarget.value;
                setAddressValues((current) => ({
                  ...current,
                  latitude,
                }));
              }}
              placeholder="24.8607"
              value={addressValues.latitude}
            />
          </label>
          <label className="text-sm font-medium text-gray-800">
            Longitude (optional)
            <input
              className="mt-1 block w-full rounded-lg border border-gray-300 px-3 py-2"
              inputMode="decimal"
              onChange={(event) => {
                const longitude = event.currentTarget.value;
                setAddressValues((current) => ({
                  ...current,
                  longitude,
                }));
              }}
              placeholder="67.0011"
              value={addressValues.longitude}
            />
          </label>
          <div className="flex flex-wrap items-center gap-3 sm:col-span-2">
            <button
              className="rounded-xl bg-gray-950 px-4 py-2.5 text-sm font-semibold text-white hover:bg-gray-800 disabled:opacity-60"
              disabled={createAddress.isPending}
              type="submit"
            >
              {createAddress.isPending ? "Saving…" : "Save address"}
            </button>
            <button
              className="rounded-xl border border-gray-300 px-4 py-2.5 text-sm font-semibold text-gray-800 hover:bg-gray-50"
              onClick={detectLocation}
              type="button"
            >
              Use current location
            </button>
            {locationMessage && (
              <span className="text-sm text-gray-600" role="status">
                {locationMessage}
              </span>
            )}
          </div>
        </form>
        {createAddress.isError && (
          <p className="mt-3 text-sm text-red-700" role="alert">
            {getMarketplaceErrorMessage(createAddress.error)}
          </p>
        )}
        {setDefaultAddress.isError && (
          <p className="mt-3 text-sm text-red-700" role="alert">
            {getMarketplaceErrorMessage(setDefaultAddress.error)}
          </p>
        )}
        {deleteAddress.isError && (
          <p className="mt-3 text-sm text-red-700" role="alert">
            {getMarketplaceErrorMessage(deleteAddress.error)}
          </p>
        )}
      </section>
    </div>
  );
}
