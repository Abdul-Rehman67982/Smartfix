import { useQuery } from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState } from "react";

import type {
  CustomerAddressRead,
  DiscoverProfessionalsApiV1MarketplaceProfessionalsGetParams,
} from "../../../api/generated/models";
import {
  discoverProfessionalsApiV1MarketplaceProfessionalsGet,
  listMarketplaceCategoriesApiV1MarketplaceCategoriesGet,
} from "../../../api/generated/customer-marketplace/customer-marketplace";
import { listMyCustomerAddressesApiV1CustomersMeAddressesGet } from "../../../api/generated/customers/customers";
import ErrorState from "../../../components/common/ErrorState";
import LoadingState from "../../../components/common/LoadingState";
import ProfessionalCard from "../components/ProfessionalCard";
import ProfessionalMap from "../components/ProfessionalMap";
import {
  customerAddressesQueryKey,
  getMarketplaceErrorMessage,
  marketplaceCategoriesQueryKey,
} from "../marketplace-utils";

interface Filters {
  query: string;
  categoryId: string;
  providerType: "" | "individual" | "shop";
  city: string;
  latitude: string;
  longitude: string;
  radiusKm: string;
  minRating: string;
  minPriceMinor: string;
  maxPriceMinor: string;
  availableOnly: boolean;
  sort: "nearest" | "highest_rated" | "lowest_price";
}

const initialFilters: Filters = {
  query: "",
  categoryId: "",
  providerType: "",
  city: "",
  latitude: "",
  longitude: "",
  radiusKm: "",
  minRating: "",
  minPriceMinor: "",
  maxPriceMinor: "",
  availableOnly: false,
  sort: "highest_rated",
};

function addressCoordinates(address: CustomerAddressRead) {
  return {
    latitude: address.latitude === null ? "" : String(address.latitude),
    longitude: address.longitude === null ? "" : String(address.longitude),
  };
}

export default function CustomerMarketplacePage() {
  const [filters, setFilters] = useState(initialFilters);
  const [selectedAddressId, setSelectedAddressId] = useState("");
  const [page, setPage] = useState(1);
  const [view, setView] = useState<"list" | "map">("list");
  const [locationMessage, setLocationMessage] = useState<string | null>(null);
  const defaultAddressInitialized = useRef(false);

  const categoriesQuery = useQuery({
    queryKey: marketplaceCategoriesQueryKey,
    queryFn: listMarketplaceCategoriesApiV1MarketplaceCategoriesGet,
  });
  const addressesQuery = useQuery({
    queryKey: customerAddressesQueryKey,
    queryFn: listMyCustomerAddressesApiV1CustomersMeAddressesGet,
  });

  useEffect(() => {
    if (defaultAddressInitialized.current || !addressesQuery.data) {
      return;
    }
    defaultAddressInitialized.current = true;
    const defaultAddress = addressesQuery.data.find(
      (address) => address.is_default,
    );
    if (defaultAddress) {
      setSelectedAddressId(defaultAddress.id);
      setFilters((current) => ({
        ...current,
        city: defaultAddress.city,
        ...addressCoordinates(defaultAddress),
      }));
    }
  }, [addressesQuery.data]);

  function setFilter<Key extends keyof Filters>(key: Key, value: Filters[Key]) {
    setFilters((current) => ({ ...current, [key]: value }));
    setPage(1);
  }

  const latitude = filters.latitude.trim() ? Number(filters.latitude) : null;
  const longitude = filters.longitude.trim() ? Number(filters.longitude) : null;
  const coordinatesIncomplete = (latitude === null) !== (longitude === null);
  const coordinatesValid =
    (latitude === null && longitude === null) ||
    (latitude !== null &&
      longitude !== null &&
      Number.isFinite(latitude) &&
      Number.isFinite(longitude) &&
      latitude >= -90 &&
      latitude <= 90 &&
      longitude >= -180 &&
      longitude <= 180);
  const minimumPriceInput = filters.minPriceMinor.trim()
    ? Number(filters.minPriceMinor)
    : undefined;
  const maximumPriceInput = filters.maxPriceMinor.trim()
    ? Number(filters.maxPriceMinor)
    : undefined;
  const minimumPrice =
    minimumPriceInput === undefined
      ? undefined
      : Math.round(minimumPriceInput * 100);
  const maximumPrice =
    maximumPriceInput === undefined
      ? undefined
      : Math.round(maximumPriceInput * 100);
  const invalidPrices =
    (minimumPriceInput !== undefined &&
      (!Number.isFinite(minimumPriceInput) || minimumPriceInput < 0)) ||
    (maximumPriceInput !== undefined &&
      (!Number.isFinite(maximumPriceInput) || maximumPriceInput < 0)) ||
    (minimumPrice !== undefined &&
      maximumPrice !== undefined &&
      minimumPrice > maximumPrice);
  const invalidDistance =
    filters.radiusKm !== "" &&
    (latitude === null ||
      !Number.isFinite(Number(filters.radiusKm)) ||
      Number(filters.radiusKm) < 1 ||
      Number(filters.radiusKm) > 100);
  const hasCoordinates =
    coordinatesValid && latitude !== null && longitude !== null;
  const invalidSort = filters.sort === "nearest" && !hasCoordinates;

  const searchParams = useMemo<DiscoverProfessionalsApiV1MarketplaceProfessionalsGetParams>(
    () => {
      const params: DiscoverProfessionalsApiV1MarketplaceProfessionalsGetParams =
        {
          q: filters.query.trim() || undefined,
          category_id: filters.categoryId || undefined,
          provider_type: filters.providerType || undefined,
          city: filters.city.trim() || undefined,
          latitude: latitude ?? undefined,
          longitude: longitude ?? undefined,
          radius_km: filters.radiusKm
            ? Number(filters.radiusKm)
            : undefined,
          min_rating: filters.minRating
            ? Number(filters.minRating)
            : undefined,
          min_price_minor: minimumPrice,
          max_price_minor: maximumPrice,
          available_only: filters.availableOnly,
          sort: filters.sort,
          page,
          page_size: 12,
        };
      return params;
    },
    [filters, latitude, longitude, maximumPrice, minimumPrice, page],
  );
  const professionalsQuery = useQuery({
    queryKey: ["marketplace", "professionals", searchParams],
    queryFn: () =>
      discoverProfessionalsApiV1MarketplaceProfessionalsGet(searchParams),
    enabled:
      coordinatesValid && !invalidPrices && !invalidDistance && !invalidSort,
  });

  function chooseAddress(addressId: string) {
    setSelectedAddressId(addressId);
    setLocationMessage(null);
    const address = addressesQuery.data?.find((item) => item.id === addressId);
    if (address) {
      setFilters((current) => ({
        ...current,
        city: address.city,
        ...addressCoordinates(address),
      }));
    }
    setPage(1);
  }

  function useCurrentLocation() {
    setLocationMessage(null);
    if (!navigator.geolocation) {
      setLocationMessage("Location detection is not supported by this browser.");
      return;
    }
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => {
        setSelectedAddressId("");
        setFilters((current) => ({
          ...current,
          latitude: coords.latitude.toFixed(6),
          longitude: coords.longitude.toFixed(6),
        }));
        setLocationMessage(
          "Current location set. Enter a city if you want to narrow the search.",
        );
        setPage(1);
      },
      () => {
        setLocationMessage(
          "Location access was unavailable. Choose a saved address or enter coordinates manually.",
        );
      },
      { enableHighAccuracy: true, timeout: 10_000, maximumAge: 60_000 },
    );
  }

  const categories = categoriesQuery.data ?? [];
  const professionals = professionalsQuery.data?.items ?? [];
  const totalPages = Math.max(
    1,
    Math.ceil((professionalsQuery.data?.total ?? 0) / 12),
  );

  return (
    <div className="space-y-7">
      <header className="rounded-3xl bg-gray-950 px-6 py-8 text-white sm:px-9 sm:py-10">
        <p className="text-sm font-semibold text-green-300">
          SmartFix marketplace
        </p>
        <h1 className="mt-2 text-3xl font-bold tracking-tight sm:text-4xl">
          Find trusted home-service professionals
        </h1>
        <p className="mt-3 max-w-2xl text-sm leading-6 text-gray-300 sm:text-base">
          Compare real professional profiles, services, prices, availability,
          and customer ratings in your area.
        </p>
      </header>

      <section
        aria-labelledby="marketplace-filters-heading"
        className="rounded-2xl border border-gray-200 bg-white p-5 shadow-sm sm:p-7"
      >
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <h2
              className="text-xl font-bold text-gray-950"
              id="marketplace-filters-heading"
            >
              Search and filters
            </h2>
            <p className="mt-1 text-sm text-gray-600">
              Results use published professional profiles and their actual
              service listings.
            </p>
          </div>
          <div className="flex rounded-xl border border-gray-200 p-1" role="group" aria-label="Results view">
            <button
              aria-pressed={view === "list"}
              className={`rounded-lg px-3 py-2 text-sm font-semibold ${view === "list" ? "bg-gray-950 text-white" : "text-gray-700 hover:bg-gray-50"}`}
              onClick={() => setView("list")}
              type="button"
            >
              List
            </button>
            <button
              aria-pressed={view === "map"}
              className={`rounded-lg px-3 py-2 text-sm font-semibold ${view === "map" ? "bg-gray-950 text-white" : "text-gray-700 hover:bg-gray-50"}`}
              onClick={() => setView("map")}
              type="button"
            >
              Map
            </button>
          </div>
        </div>

        <div className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <label className="text-sm font-medium text-gray-800">
            Search by professional, service, or category
            <input
              className="mt-1 block w-full rounded-lg border border-gray-300 px-3 py-2"
              maxLength={100}
              onChange={(event) => setFilter("query", event.currentTarget.value)}
              placeholder="e.g. faucet repair"
              type="search"
              value={filters.query}
            />
          </label>
          <label className="text-sm font-medium text-gray-800">
            Service category
            <select
              className="mt-1 block w-full rounded-lg border border-gray-300 bg-white px-3 py-2"
              onChange={(event) => setFilter("categoryId", event.currentTarget.value)}
              value={filters.categoryId}
            >
              <option value="">All categories</option>
              {categories.map((category) => (
                <option key={category.id} value={category.id}>
                  {category.parent_id ? `— ${category.name}` : category.name}
                </option>
              ))}
            </select>
          </label>
          <label className="text-sm font-medium text-gray-800">
            Professional type
            <select
              className="mt-1 block w-full rounded-lg border border-gray-300 bg-white px-3 py-2"
              onChange={(event) =>
                setFilter(
                  "providerType",
                  event.currentTarget.value as Filters["providerType"],
                )
              }
              value={filters.providerType}
            >
              <option value="">Technicians and shops</option>
              <option value="individual">Individual technician</option>
              <option value="shop">Service shop</option>
            </select>
          </label>
          <label className="text-sm font-medium text-gray-800">
            City or service area
            <input
              className="mt-1 block w-full rounded-lg border border-gray-300 px-3 py-2"
              maxLength={120}
              onChange={(event) => setFilter("city", event.currentTarget.value)}
              placeholder="Enter a city"
              value={filters.city}
            />
          </label>
          <label className="text-sm font-medium text-gray-800">
            Saved location
            <select
              className="mt-1 block w-full rounded-lg border border-gray-300 bg-white px-3 py-2"
              onChange={(event) => chooseAddress(event.currentTarget.value)}
              value={selectedAddressId}
            >
              <option value="">Manual / current location</option>
              {(addressesQuery.data ?? []).map((address) => (
                <option key={address.id} value={address.id}>
                  {address.label} · {address.city}
                </option>
              ))}
            </select>
          </label>
          <div className="flex items-end">
            <button
              className="w-full rounded-xl border border-gray-300 px-4 py-2.5 text-sm font-semibold text-gray-800 hover:bg-gray-50"
              onClick={useCurrentLocation}
              type="button"
            >
              Use current location
            </button>
          </div>
        </div>

        <div className="mt-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <label className="text-sm font-medium text-gray-800">
            Latitude
            <input
              className="mt-1 block w-full rounded-lg border border-gray-300 px-3 py-2"
              inputMode="decimal"
              onChange={(event) => {
                setSelectedAddressId("");
                setFilter("latitude", event.currentTarget.value);
              }}
              placeholder="Optional"
              value={filters.latitude}
            />
          </label>
          <label className="text-sm font-medium text-gray-800">
            Longitude
            <input
              className="mt-1 block w-full rounded-lg border border-gray-300 px-3 py-2"
              inputMode="decimal"
              onChange={(event) => {
                setSelectedAddressId("");
                setFilter("longitude", event.currentTarget.value);
              }}
              placeholder="Optional"
              value={filters.longitude}
            />
          </label>
          <label className="text-sm font-medium text-gray-800">
            Max distance
            <select
              className="mt-1 block w-full rounded-lg border border-gray-300 bg-white px-3 py-2 disabled:bg-gray-50"
              disabled={!hasCoordinates}
              onChange={(event) => setFilter("radiusKm", event.currentTarget.value)}
              value={filters.radiusKm}
            >
              <option value="">Any distance</option>
              <option value="5">Within 5 km</option>
              <option value="10">Within 10 km</option>
              <option value="25">Within 25 km</option>
              <option value="50">Within 50 km</option>
              <option value="100">Within 100 km</option>
            </select>
          </label>
          <label className="text-sm font-medium text-gray-800">
            Minimum rating
            <select
              className="mt-1 block w-full rounded-lg border border-gray-300 bg-white px-3 py-2"
              onChange={(event) => setFilter("minRating", event.currentTarget.value)}
              value={filters.minRating}
            >
              <option value="">Any rating</option>
              <option value="3">3+ stars</option>
              <option value="4">4+ stars</option>
              <option value="4.5">4.5+ stars</option>
            </select>
          </label>
          <label className="text-sm font-medium text-gray-800">
            Minimum price (PKR)
            <input
              className="mt-1 block w-full rounded-lg border border-gray-300 px-3 py-2"
              min={0}
              step="0.01"
              onChange={(event) => setFilter("minPriceMinor", event.currentTarget.value)}
              placeholder="No minimum"
              type="number"
              value={filters.minPriceMinor}
            />
          </label>
          <label className="text-sm font-medium text-gray-800">
            Maximum price (PKR)
            <input
              className="mt-1 block w-full rounded-lg border border-gray-300 px-3 py-2"
              min={0}
              step="0.01"
              onChange={(event) => setFilter("maxPriceMinor", event.currentTarget.value)}
              placeholder="No maximum"
              type="number"
              value={filters.maxPriceMinor}
            />
          </label>
          <label className="text-sm font-medium text-gray-800">
            Sort by
            <select
              className="mt-1 block w-full rounded-lg border border-gray-300 bg-white px-3 py-2"
              onChange={(event) =>
                setFilter("sort", event.currentTarget.value as Filters["sort"])
              }
              value={filters.sort}
            >
              <option value="highest_rated">Highest rated</option>
              <option disabled={!hasCoordinates} value="nearest">
                Nearest
              </option>
              <option value="lowest_price">Lowest price</option>
            </select>
          </label>
          <label className="flex items-center gap-2 self-end pb-2 text-sm font-medium text-gray-800">
            <input
              checked={filters.availableOnly}
              className="size-4 accent-green-800"
              onChange={(event) =>
                setFilter("availableOnly", event.currentTarget.checked)
              }
              type="checkbox"
            />
            Available now
          </label>
        </div>
        {locationMessage && (
          <p className="mt-3 text-sm text-gray-600" role="status">
            {locationMessage}
          </p>
        )}
        {coordinatesIncomplete && (
          <p className="mt-3 text-sm text-amber-800" role="alert">
            Enter both latitude and longitude to search by distance.
          </p>
        )}
        {!coordinatesValid && !coordinatesIncomplete && (
          <p className="mt-3 text-sm text-amber-800" role="alert">
            Enter valid coordinates within latitude −90 to 90 and longitude
            −180 to 180.
          </p>
        )}
        {invalidPrices && (
          <p className="mt-3 text-sm text-amber-800" role="alert">
            Enter non-negative prices and ensure the minimum is not greater
            than the maximum.
          </p>
        )}
        {invalidDistance && (
          <p className="mt-3 text-sm text-amber-800" role="alert">
            Distance filtering requires a location and a radius from 1 to 100
            km.
          </p>
        )}
        {invalidSort && (
          <p className="mt-3 text-sm text-amber-800" role="alert">
            Add both coordinates before sorting by distance.
          </p>
        )}
        {categoriesQuery.isError && (
          <p className="mt-3 text-sm text-red-700" role="alert">
            Service categories couldn’t be loaded. {getMarketplaceErrorMessage(categoriesQuery.error)}
          </p>
        )}
        {addressesQuery.isError && (
          <p className="mt-3 text-sm text-red-700" role="alert">
            Saved addresses couldn’t be loaded. {getMarketplaceErrorMessage(addressesQuery.error)}
          </p>
        )}
      </section>

      <section aria-label="Professional search results" className="space-y-5">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h2 className="text-2xl font-bold tracking-tight text-gray-950">
              Professionals near you
            </h2>
            {!professionalsQuery.isPending &&
              !professionalsQuery.isError && (
                <p className="mt-1 text-sm text-gray-600">
                  {professionalsQuery.data.total} matching{" "}
                  {professionalsQuery.data.total === 1
                    ? "professional"
                    : "professionals"}
                </p>
              )}
          </div>
        </div>

        {!coordinatesValid || invalidPrices || invalidDistance || invalidSort ? (
          <div className="rounded-2xl border border-dashed border-gray-300 bg-gray-50 p-6 text-sm text-gray-700">
            Correct the highlighted filters to load professional results.
          </div>
        ) : professionalsQuery.isPending ? (
          <div className="rounded-2xl border border-gray-200 p-6">
            <LoadingState label="Searching professional listings" />
          </div>
        ) : professionalsQuery.isError ? (
          <div className="space-y-3">
            <ErrorState
              title="Professionals couldn’t be loaded"
              message={getMarketplaceErrorMessage(professionalsQuery.error)}
            />
            <button
              className="rounded-lg border border-gray-300 px-4 py-2 text-sm font-semibold"
              onClick={() => void professionalsQuery.refetch()}
              type="button"
            >
              Retry search
            </button>
          </div>
        ) : professionalsQuery.data.total === 0 ? (
          <div className="rounded-2xl border border-dashed border-gray-300 bg-gray-50 p-8">
            <h3 className="font-semibold text-gray-950">
              No professionals match these filters
            </h3>
            <p className="mt-2 text-sm leading-6 text-gray-600">
              Try a broader service area, remove a filter, or check back as
              professionals publish services in your area.
            </p>
          </div>
        ) : view === "map" ? (
          <ProfessionalMap
            latitude={latitude}
            longitude={longitude}
            professionals={professionals}
          />
        ) : (
          <div className="grid gap-5 md:grid-cols-2 xl:grid-cols-3">
            {professionals.map((professional) => (
              <ProfessionalCard
                key={professional.id}
                professional={professional}
              />
            ))}
          </div>
        )}

        {professionalsQuery.data && totalPages > 1 && (
          <div className="flex items-center justify-between border-t border-gray-200 pt-4">
            <p className="text-sm text-gray-600">
              Page {page} of {totalPages}
            </p>
            <div className="flex gap-2">
              <button
                className="rounded-lg border border-gray-300 px-3 py-2 text-sm font-semibold disabled:cursor-not-allowed disabled:opacity-50"
                disabled={page <= 1}
                onClick={() => setPage((current) => current - 1)}
                type="button"
              >
                Previous
              </button>
              <button
                className="rounded-lg border border-gray-300 px-3 py-2 text-sm font-semibold disabled:cursor-not-allowed disabled:opacity-50"
                disabled={page >= totalPages}
                onClick={() => setPage((current) => current + 1)}
                type="button"
              >
                Next
              </button>
            </div>
          </div>
        )}
      </section>
    </div>
  );
}
