import { divIcon, type LatLngTuple } from "leaflet";
import {
  MapContainer,
  Marker,
  Popup,
  TileLayer,
} from "react-leaflet";
import { Link } from "react-router-dom";

import type { ProfessionalListing } from "../../../api/generated/models";
import { formatPrice } from "../marketplace-utils";
import "leaflet/dist/leaflet.css";

const professionalMarkerIcon = divIcon({
  className: "professional-map-marker",
  html: '<span style="display:block;width:18px;height:18px;border:3px solid white;border-radius:50%;background:#15803d;box-shadow:0 1px 5px #11182788"></span>',
  iconSize: [18, 18],
  iconAnchor: [9, 9],
});

export default function ProfessionalMap({
  professionals,
  latitude,
  longitude,
}: {
  professionals: ProfessionalListing[];
  latitude: number | null;
  longitude: number | null;
}) {
  const mappedProfessionals = professionals.flatMap((professional) => {
    const mappedLatitude = professional.approximate_latitude;
    const mappedLongitude = professional.approximate_longitude;
    if (mappedLatitude === null || mappedLongitude === null) {
      return [];
    }
    const position: LatLngTuple = [mappedLatitude, mappedLongitude];
    return [{ professional, position }];
  });
  const center: LatLngTuple =
    latitude !== null && longitude !== null
      ? [latitude, longitude]
      : mappedProfessionals[0]
        ? mappedProfessionals[0].position
        : [0, 0];

  if (mappedProfessionals.length === 0 && (latitude === null || longitude === null)) {
    return (
      <div className="grid min-h-72 place-items-center rounded-2xl border border-dashed border-gray-300 bg-gray-50 p-6 text-center">
        <div>
          <h2 className="font-semibold text-gray-950">Map location needed</h2>
          <p className="mt-2 max-w-md text-sm leading-6 text-gray-600">
            Choose a saved address with coordinates or use your current
            location. Professional markers are approximate for privacy.
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="overflow-hidden rounded-2xl border border-gray-200">
      <MapContainer
        center={center}
        className="h-[28rem] w-full"
        scrollWheelZoom
        zoom={12}
      >
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        />
        {mappedProfessionals.map(({ professional, position }) => (
          <Marker
            icon={professionalMarkerIcon}
            key={professional.id}
            position={position}
          >
            <Popup>
              <div className="space-y-1">
                <p className="font-semibold">{professional.display_name}</p>
                <p>
                  {professional.rating === null
                    ? "No reviews yet"
                    : `${professional.rating.toFixed(1)} / 5 · ${professional.review_count} reviews`}
                </p>
                <p>
                  From{" "}
                  {formatPrice(
                    professional.min_price_minor,
                    professional.currency,
                  )}
                </p>
                <Link to={`/customer/professionals/${professional.id}`}>
                  View profile
                </Link>
              </div>
            </Popup>
          </Marker>
        ))}
      </MapContainer>
      <p className="bg-gray-50 px-4 py-2 text-xs text-gray-600">
        Map pins are rounded to approximately 1 km; exact professional
        coordinates are not shared.
      </p>
    </div>
  );
}
