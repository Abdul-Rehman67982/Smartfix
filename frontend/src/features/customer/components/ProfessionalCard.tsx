import { Link } from "react-router-dom";

import type { ProfessionalListing } from "../../../api/generated/models";
import { formatPrice } from "../marketplace-utils";

export default function ProfessionalCard({
  professional,
}: {
  professional: ProfessionalListing;
}) {
  return (
    <article className="flex h-full flex-col rounded-2xl border border-gray-200 bg-white p-5 shadow-sm transition hover:border-green-300 hover:shadow-md">
      <div className="flex items-start gap-4">
        {professional.profile_image_url ? (
          <img
            alt=""
            className="size-14 shrink-0 rounded-2xl object-cover"
            loading="lazy"
            referrerPolicy="no-referrer"
            src={professional.profile_image_url}
          />
        ) : (
          <div
            aria-hidden="true"
            className="grid size-14 shrink-0 place-items-center rounded-2xl bg-green-50 text-lg font-bold text-green-900"
          >
            {professional.display_name.slice(0, 1).toUpperCase()}
          </div>
        )}
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="truncate text-lg font-bold text-gray-950">
              {professional.display_name}
            </h2>
            <span className="rounded-full bg-gray-100 px-2 py-1 text-[11px] font-semibold uppercase tracking-wide text-gray-700">
              {professional.provider_type === "shop" ? "Service shop" : "Technician"}
            </span>
            {professional.is_professionally_verified && (
              <span className="rounded-full bg-blue-50 px-2 py-1 text-[11px] font-semibold text-blue-800">
                Verified
              </span>
            )}
          </div>
          <p className="mt-1 text-sm text-gray-600">
            {professional.location_city ||
              (professional.service_areas.length > 0
                ? professional.service_areas.join(", ")
                : "Service area not provided")}
          </p>
        </div>
      </div>

      <p className="mt-4 line-clamp-3 min-h-14 text-sm leading-6 text-gray-700">
        {professional.bio || "Professional profile"}
      </p>

      <div className="mt-4 grid grid-cols-2 gap-3 text-sm">
        <div>
          <p className="text-xs font-medium uppercase tracking-wide text-gray-500">
            Rating
          </p>
          <p className="mt-1 font-semibold text-gray-900">
            {professional.rating === null
              ? "New"
              : `${professional.rating.toFixed(1)} / 5`}
            <span className="ml-1 font-normal text-gray-500">
              ({professional.review_count})
            </span>
          </p>
        </div>
        <div>
          <p className="text-xs font-medium uppercase tracking-wide text-gray-500">
            From
          </p>
          <p className="mt-1 font-semibold text-gray-900">
            {formatPrice(professional.min_price_minor, professional.currency)}
          </p>
        </div>
        <div>
          <p className="text-xs font-medium uppercase tracking-wide text-gray-500">
            Experience
          </p>
          <p className="mt-1 font-semibold text-gray-900">
            {professional.experience_years}{" "}
            {professional.experience_years === 1 ? "year" : "years"}
          </p>
        </div>
        <div>
          <p className="text-xs font-medium uppercase tracking-wide text-gray-500">
            Availability
          </p>
          <p
            className={
              professional.is_available
                ? "mt-1 font-semibold text-green-800"
                : "mt-1 font-semibold text-gray-600"
            }
          >
            {professional.is_available ? "Available" : "Currently unavailable"}
          </p>
        </div>
      </div>

      {professional.skills.length > 0 && (
        <ul aria-label="Professional skills" className="mt-4 flex flex-wrap gap-2">
          {professional.skills.slice(0, 4).map((skill) => (
            <li
              className="rounded-full border border-gray-200 px-2.5 py-1 text-xs text-gray-700"
              key={skill}
            >
              {skill}
            </li>
          ))}
        </ul>
      )}

      <div className="mt-auto flex items-center justify-between gap-3 border-t border-gray-100 pt-4">
        <span className="text-xs text-gray-500">
          {professional.distance_km === null
            ? "Distance unavailable"
            : `${professional.distance_km.toFixed(1)} km away`}
        </span>
        <Link
          className="rounded-lg bg-gray-950 px-4 py-2 text-sm font-semibold text-white hover:bg-gray-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-green-700"
          to={`/customer/professionals/${professional.id}`}
        >
          View profile
        </Link>
      </div>
    </article>
  );
}
