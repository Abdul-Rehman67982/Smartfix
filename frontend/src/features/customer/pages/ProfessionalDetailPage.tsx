import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";

import {
  getProfessionalDetailApiV1MarketplaceProfessionalsWorkerIdGet,
} from "../../../api/generated/customer-marketplace/customer-marketplace";
import type { ServiceRequestRead } from "../../../api/generated/models";
import ErrorState from "../../../components/common/ErrorState";
import LoadingState from "../../../components/common/LoadingState";
import ServiceRequestForm from "../components/ServiceRequestForm";
import { formatPrice, getMarketplaceErrorMessage } from "../marketplace-utils";

export default function ProfessionalDetailPage() {
  const { professionalId } = useParams();
  const [createdRequest, setCreatedRequest] =
    useState<ServiceRequestRead | null>(null);
  const profileQuery = useQuery({
    queryKey: ["marketplace", "professional", professionalId],
    queryFn: () =>
      getProfessionalDetailApiV1MarketplaceProfessionalsWorkerIdGet(
        professionalId ?? "",
      ),
    enabled: Boolean(professionalId),
  });

  if (!professionalId) {
    return (
      <ErrorState
        title="Professional unavailable"
        message="This professional link is incomplete."
      />
    );
  }
  if (profileQuery.isPending) {
    return <LoadingState label="Loading professional profile" />;
  }
  if (profileQuery.isError) {
    return (
      <div className="space-y-4">
        <ErrorState
          title="Professional profile unavailable"
          message={getMarketplaceErrorMessage(profileQuery.error)}
        />
        <Link
          className="inline-flex rounded-lg border border-gray-300 px-4 py-2 text-sm font-semibold text-gray-800"
          to="/customer/marketplace"
        >
          Back to marketplace
        </Link>
      </div>
    );
  }

  const professional = profileQuery.data;
  return (
    <div className="space-y-7">
      <Link
        className="inline-flex text-sm font-semibold text-green-800 hover:text-green-950"
        to="/customer/marketplace"
      >
        ← Back to professionals
      </Link>

      <header className="rounded-3xl border border-gray-200 bg-white p-6 shadow-sm sm:p-9">
        <div className="flex flex-col gap-6 sm:flex-row sm:items-start">
          {professional.profile_image_url ? (
            <img
              alt={`${professional.display_name} profile`}
              className="size-24 rounded-3xl object-cover"
              referrerPolicy="no-referrer"
              src={professional.profile_image_url}
            />
          ) : (
            <div
              aria-hidden="true"
              className="grid size-24 shrink-0 place-items-center rounded-3xl bg-green-50 text-3xl font-bold text-green-900"
            >
              {professional.display_name.slice(0, 1).toUpperCase()}
            </div>
          )}
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-2">
              <p className="text-sm font-semibold text-green-800">
                {professional.provider_type === "shop"
                  ? "Service shop"
                  : "Individual technician"}
              </p>
              <span
                className={
                  professional.is_available
                    ? "rounded-full bg-green-50 px-2.5 py-1 text-xs font-semibold text-green-800"
                    : "rounded-full bg-gray-100 px-2.5 py-1 text-xs font-semibold text-gray-700"
                }
              >
                {professional.is_available ? "Available" : "Currently unavailable"}
              </span>
              {professional.is_professionally_verified && (
                <span className="rounded-full bg-blue-50 px-2.5 py-1 text-xs font-semibold text-blue-800">
                  Verified professional
                </span>
              )}
            </div>
            <h1 className="mt-1 break-words text-3xl font-bold tracking-tight text-gray-950">
              {professional.display_name}
            </h1>
            <p className="mt-2 text-sm text-gray-600">
              {professional.location_city ||
                professional.service_areas.join(", ") ||
                "Service area not provided"}
            </p>
            <div className="mt-4 flex flex-wrap gap-x-6 gap-y-2 text-sm text-gray-700">
              <span>
                {professional.rating === null
                  ? "No reviews yet"
                  : `${professional.rating.toFixed(1)} / 5`}
                {professional.review_count > 0 &&
                  ` · ${professional.review_count} reviews`}
              </span>
              <span>
                {professional.experience_years}{" "}
                {professional.experience_years === 1 ? "year" : "years"} of
                experience
              </span>
              <span>
                Services from{" "}
                {formatPrice(
                  professional.min_price_minor,
                  professional.currency,
                )}
              </span>
            </div>
          </div>
        </div>
        {professional.bio && (
          <p className="mt-6 max-w-4xl whitespace-pre-wrap text-sm leading-7 text-gray-700">
            {professional.bio}
          </p>
        )}
        {professional.skills.length > 0 && (
          <ul aria-label="Professional skills" className="mt-5 flex flex-wrap gap-2">
            {professional.skills.map((skill) => (
              <li
                className="rounded-full border border-gray-200 px-3 py-1.5 text-sm text-gray-700"
                key={skill}
              >
                {skill}
              </li>
            ))}
          </ul>
        )}
      </header>

      <section
        aria-labelledby="professional-services-heading"
        className="rounded-2xl border border-gray-200 bg-white p-5 shadow-sm sm:p-7"
      >
        <h2
          className="text-xl font-bold text-gray-950"
          id="professional-services-heading"
        >
          Services and pricing
        </h2>
        <ul className="mt-4 grid gap-3 md:grid-cols-2">
          {professional.services.map((service) => (
            <li
              className="rounded-xl border border-gray-200 p-4"
              key={service.id}
            >
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <p className="text-xs font-semibold uppercase tracking-wide text-green-800">
                    {service.category_name}
                  </p>
                  <h3 className="mt-1 font-semibold text-gray-950">
                    {service.title}
                  </h3>
                </div>
                <p className="font-bold text-gray-950">
                  {formatPrice(service.price_minor, service.currency)}
                </p>
              </div>
              {service.description && (
                <p className="mt-2 text-sm leading-6 text-gray-600">
                  {service.description}
                </p>
              )}
              {service.duration_minutes && (
                <p className="mt-2 text-xs text-gray-500">
                  Estimated duration: {service.duration_minutes} minutes
                </p>
              )}
            </li>
          ))}
        </ul>
        {professional.services.length === 0 && (
          <p className="mt-3 text-sm text-gray-600">
            No active service listings are available.
          </p>
        )}
      </section>

      {professional.is_available ? (
        <ServiceRequestForm
          key={professional.id}
          onCreated={setCreatedRequest}
          professional={{
            id: professional.id,
            displayName: professional.display_name,
            services: professional.services,
          }}
        />
      ) : (
        <p className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-950">
          This professional is currently unavailable for new bookings.
        </p>
      )}
      {createdRequest && (
        <p
          className="rounded-xl border border-green-200 bg-green-50 p-4 text-sm text-green-900"
          role="status"
        >
          Your request has been sent to {professional.display_name}.{" "}
          <Link className="font-semibold underline" to="/customer">
            View your requests
          </Link>
        </p>
      )}

      <section className="grid gap-6 lg:grid-cols-2">
        <div className="rounded-2xl border border-gray-200 bg-white p-5 shadow-sm sm:p-7">
          <h2 className="text-xl font-bold text-gray-950">Service areas</h2>
          <ul className="mt-3 flex flex-wrap gap-2">
            {professional.service_areas.map((area) => (
              <li
                className="rounded-full bg-gray-100 px-3 py-1.5 text-sm text-gray-700"
                key={area}
              >
                {area}
              </li>
            ))}
          </ul>
          {professional.service_areas.length === 0 &&
            !professional.location_city && (
              <p className="mt-3 text-sm text-gray-600">
                Service areas have not been listed.
              </p>
            )}
          {professional.location_city && (
            <p className="mt-3 text-sm text-gray-700">
              Primary city: {professional.location_city}
            </p>
          )}
        </div>

        <div className="rounded-2xl border border-gray-200 bg-white p-5 shadow-sm sm:p-7">
          <h2 className="text-xl font-bold text-gray-950">
            Previous work portfolio
          </h2>
          {professional.portfolio.length > 0 ? (
            <ul className="mt-4 grid grid-cols-2 gap-3">
              {professional.portfolio.map((item) => (
                <li className="overflow-hidden rounded-xl border border-gray-200" key={item.id}>
                  <img
                    alt={item.caption || "Professional portfolio work"}
                    className="aspect-square w-full object-cover"
                    loading="lazy"
                    referrerPolicy="no-referrer"
                    src={item.image_url}
                  />
                  {item.caption && (
                    <p className="p-3 text-sm text-gray-700">{item.caption}</p>
                  )}
                </li>
              ))}
            </ul>
          ) : (
            <p className="mt-3 text-sm text-gray-600">
              No portfolio images have been shared.
            </p>
          )}
        </div>
      </section>

      <section
        aria-labelledby="professional-reviews-heading"
        className="rounded-2xl border border-gray-200 bg-white p-5 shadow-sm sm:p-7"
      >
        <h2
          className="text-xl font-bold text-gray-950"
          id="professional-reviews-heading"
        >
          Customer reviews
        </h2>
        {professional.reviews.length > 0 ? (
          <ul className="mt-4 divide-y divide-gray-100">
            {professional.reviews.map((review) => (
              <li className="py-4 first:pt-0 last:pb-0" key={review.id}>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="font-semibold text-gray-950">
                    {review.rating} / 5
                  </p>
                  <time className="text-xs text-gray-500" dateTime={review.created_at}>
                    {new Intl.DateTimeFormat(undefined, {
                      dateStyle: "medium",
                    }).format(new Date(review.created_at))}
                  </time>
                </div>
                {review.comment && (
                  <p className="mt-2 whitespace-pre-wrap text-sm leading-6 text-gray-700">
                    {review.comment}
                  </p>
                )}
              </li>
            ))}
          </ul>
        ) : (
          <p className="mt-3 text-sm text-gray-600">
            No customer reviews yet.
          </p>
        )}
      </section>

    </div>
  );
}
