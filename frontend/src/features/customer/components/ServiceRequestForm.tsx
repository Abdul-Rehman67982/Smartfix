import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";

import type {
  BodyCreateServiceRequestApiV1RequestsPost,
  ProfessionalServiceDetail,
  ServiceRequestRead,
} from "../../../api/generated/models";
import { listMyCustomerAddressesApiV1CustomersMeAddressesGet } from "../../../api/generated/customers/customers";
import { createServiceRequestApiV1RequestsPost } from "../../../api/generated/service-requests/service-requests";
import {
  customerRequestsQueryKey,
  formatFileSize,
  getCustomerErrorMessage,
  getStatusLabel,
  getUploadValidationMessage,
} from "../customer-utils";
import { formatPrice } from "../marketplace-utils";

interface ServiceRequestFormProps {
  onCreated: (request: ServiceRequestRead) => void;
  initialDescription?: string;
  professional?: {
    id: string;
    displayName: string;
    services: ProfessionalServiceDetail[];
  };
}

export default function ServiceRequestForm({
  onCreated,
  initialDescription,
  professional,
}: ServiceRequestFormProps) {
  const queryClient = useQueryClient();
  const submitLock = useRef(false);
  const imageInput = useRef<HTMLInputElement>(null);
  const audioInput = useRef<HTMLInputElement>(null);
  const [description, setDescription] = useState(initialDescription ?? "");
  const [images, setImages] = useState<File[]>([]);
  const [audio, setAudio] = useState<File | null>(null);
  const [serviceId, setServiceId] = useState("");
  const [addressId, setAddressId] = useState("");
  const [preferredAt, setPreferredAt] = useState("");
  const [validationError, setValidationError] = useState<string | null>(null);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);
  const idempotencyKey = useRef<string | null>(null);
  const addressesQuery = useQuery({
    queryKey: ["customer", "addresses"],
    queryFn: () => listMyCustomerAddressesApiV1CustomersMeAddressesGet(),
    enabled: Boolean(professional),
  });

  useEffect(() => {
    if (!professional) {
      return;
    }
    if (
      professional.services.length > 0 &&
      !professional.services.some((service) => service.id === serviceId)
    ) {
      setServiceId(professional.services[0].id);
    }
  }, [professional, serviceId]);

  useEffect(() => {
    const defaultAddress = addressesQuery.data?.find(
      (address) => address.is_default,
    );
    if (!addressId && defaultAddress) {
      setAddressId(defaultAddress.id);
    }
  }, [addressId, addressesQuery.data]);

  useEffect(() => {
    if (initialDescription !== undefined) {
      setDescription(initialDescription);
    }
  }, [initialDescription]);

  const createRequest = useMutation({
    mutationFn: ({
      payload,
      key,
    }: {
      payload: BodyCreateServiceRequestApiV1RequestsPost;
      key: string | null;
    }) =>
      createServiceRequestApiV1RequestsPost(
        payload,
        key ? { headers: { "Idempotency-Key": key } } : undefined,
      ),
    onSuccess: async (request) => {
      await queryClient.invalidateQueries({ queryKey: customerRequestsQueryKey });
      onCreated(request);
    },
  });

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitLock.current || createRequest.isPending) {
      return;
    }

    const cleanedDescription = description.trim();
    if (!cleanedDescription) {
      setValidationError("Describe the service problem before submitting.");
      return;
    }
    if (cleanedDescription.length > 10_000) {
      setValidationError("The description must be 10,000 characters or fewer.");
      return;
    }

    const uploadError = getUploadValidationMessage(images, audio);
    if (uploadError) {
      setValidationError(uploadError);
      return;
    }

    const payload: BodyCreateServiceRequestApiV1RequestsPost = {
      description: cleanedDescription,
    };
    if (professional) {
      if (professional.services.length === 0) {
        setValidationError(
          "This professional has no active services available to book.",
        );
        return;
      }
      if (!serviceId) {
        setValidationError("Choose one of this professional’s services.");
        return;
      }
      if (!addressId) {
        setValidationError("Choose a saved address for the service visit.");
        return;
      }
      payload.requested_professional_id = professional.id;
      payload.service_id = serviceId;
      payload.address_id = addressId;
      if (preferredAt) {
        const selectedDate = new Date(preferredAt);
        if (Number.isNaN(selectedDate.getTime()) || selectedDate <= new Date()) {
          setValidationError("Choose a future preferred service time.");
          return;
        }
        payload.preferred_at = selectedDate.toISOString();
      }
    }
    if (images.length > 0) {
      payload.images = images;
    }
    if (audio) {
      payload.audio = audio;
    }

    submitLock.current = true;
    setValidationError(null);
    setSuccessMessage(null);

    try {
      if (professional && !idempotencyKey.current) {
        idempotencyKey.current = crypto.randomUUID();
      }
      const request = await createRequest.mutateAsync({
        payload,
        key: professional ? idempotencyKey.current : null,
      });
      setDescription("");
      setImages([]);
      setAudio(null);
      idempotencyKey.current = null;
      if (imageInput.current) {
        imageInput.current.value = "";
      }
      if (audioInput.current) {
        audioInput.current.value = "";
      }
      setSuccessMessage(
        `Your request was created with status ${getStatusLabel(request.status)}.`,
      );
    } catch (error) {
      setValidationError(getCustomerErrorMessage(error, "create"));
    } finally {
      submitLock.current = false;
    }
  }

  return (
    <section
      aria-labelledby="create-request-heading"
      className="rounded-2xl border border-gray-200 bg-white p-5 shadow-sm sm:p-7"
    >
      <div>
        <p className="text-sm font-semibold text-green-800">Get help at home</p>
        <h2
          className="mt-1 text-xl font-bold tracking-tight text-gray-950"
          id="create-request-heading"
        >
          {professional
            ? `Book ${professional.displayName}`
            : "Create a service request"}
        </h2>
        {professional && (
          <p className="mt-2 text-sm leading-6 text-gray-600">
            Your request will be sent directly to this professional and remain
            assigned to them if accepted.
          </p>
        )}
      </div>
      <form
        aria-label="Create a service request"
        className="mt-6 space-y-5"
        onSubmit={(event) => void handleSubmit(event)}
      >
        {professional && (
          <>
            <div className="grid gap-5 sm:grid-cols-2">
              <div>
                <label
                  className="mb-2 block text-sm font-medium text-gray-900"
                  htmlFor="booking-service"
                >
                  Service
                </label>
                <select
                  className="w-full rounded-xl border border-gray-300 px-3 py-2.5 text-sm focus:border-green-700 focus:outline-none focus:ring-2 focus:ring-green-700/20"
                  id="booking-service"
                  onChange={(event) => setServiceId(event.currentTarget.value)}
                  required
                  value={serviceId}
                >
                  <option value="">Choose a service</option>
                  {professional.services.map((service) => (
                    <option key={service.id} value={service.id}>
                      {service.title} —{" "}
                      {formatPrice(service.price_minor, service.currency)}
                    </option>
                  ))}
                </select>
                {professional.services.length === 0 && (
                  <p className="mt-2 text-sm text-gray-600">
                    This professional has no active services available to book.
                  </p>
                )}
              </div>
              <div>
                <label
                  className="mb-2 block text-sm font-medium text-gray-900"
                  htmlFor="booking-address"
                >
                  Service address
                </label>
                {addressesQuery.isPending ? (
                  <p className="rounded-xl border border-gray-200 px-3 py-2.5 text-sm text-gray-600">
                    Loading your saved addresses…
                  </p>
                ) : addressesQuery.isError ? (
                  <div className="space-y-2">
                    <p className="text-sm text-red-700" role="alert">
                      Your saved addresses could not be loaded.
                    </p>
                    <button
                      className="text-sm font-semibold text-green-800 underline"
                      onClick={() => void addressesQuery.refetch()}
                      type="button"
                    >
                      Retry loading addresses
                    </button>
                  </div>
                ) : addressesQuery.data?.length ? (
                  <select
                    className="w-full rounded-xl border border-gray-300 px-3 py-2.5 text-sm focus:border-green-700 focus:outline-none focus:ring-2 focus:ring-green-700/20"
                    id="booking-address"
                    onChange={(event) => setAddressId(event.currentTarget.value)}
                    required
                    value={addressId}
                  >
                    <option value="">Choose a saved address</option>
                    {addressesQuery.data.map((address) => (
                      <option key={address.id} value={address.id}>
                        {address.label} — {address.address}, {address.city}
                        {address.is_default ? " (default)" : ""}
                      </option>
                    ))}
                  </select>
                ) : (
                  <p className="text-sm leading-6 text-gray-600">
                    Add a saved address before booking.{" "}
                    <Link
                      className="font-semibold text-green-800 underline"
                      to="/customer/profile"
                    >
                      Manage addresses
                    </Link>
                  </p>
                )}
              </div>
            </div>
            <div>
              <label
                className="mb-2 block text-sm font-medium text-gray-900"
                htmlFor="booking-preferred-at"
              >
                Preferred date and time (optional)
              </label>
              <input
                className="rounded-xl border border-gray-300 px-3 py-2.5 text-sm focus:border-green-700 focus:outline-none focus:ring-2 focus:ring-green-700/20"
                id="booking-preferred-at"
                onChange={(event) => setPreferredAt(event.currentTarget.value)}
                type="datetime-local"
                value={preferredAt}
              />
            </div>
          </>
        )}
        <div>
          <label
            className="mb-2 block text-sm font-medium text-gray-900"
            htmlFor="request-description"
          >
            Describe what needs fixing
          </label>
          <textarea
            aria-describedby="request-description-help"
            className="min-h-36 w-full rounded-xl border border-gray-300 px-3 py-2.5 text-sm focus:border-green-700 focus:outline-none focus:ring-2 focus:ring-green-700/20"
            id="request-description"
            maxLength={10_000}
            minLength={1}
            name="description"
            onChange={(event) => {
              setDescription(event.currentTarget.value);
              setValidationError(null);
            }}
            required
            rows={5}
            value={description}
          />
          <p className="mt-1 text-xs text-gray-500" id="request-description-help">
            Include the problem and any helpful details. Up to 10,000 characters.
          </p>
        </div>

        <div className="grid gap-5 sm:grid-cols-2">
          <div>
            <label
              className="mb-2 block text-sm font-medium text-gray-900"
              htmlFor="request-images"
            >
              Images (optional)
            </label>
            <input
              accept=".gif,.jpg,.jpeg,.png,.webp,image/gif,image/jpeg,image/png,image/webp"
              className="block w-full text-sm text-gray-700 file:mr-3 file:rounded-lg file:border-0 file:bg-gray-100 file:px-3 file:py-2 file:text-sm file:font-semibold file:text-gray-800 hover:file:bg-gray-200"
              id="request-images"
              multiple
              name="images"
              onChange={(event) => {
                setImages(Array.from(event.currentTarget.files ?? []));
                setValidationError(null);
              }}
              ref={imageInput}
              type="file"
            />
            {images.length > 0 && (
              <ul className="mt-2 space-y-1 text-xs text-gray-600">
                {images.map((image) => (
                  <li key={`${image.name}-${image.lastModified}`}>
                    {image.name} · {formatFileSize(image.size)}
                  </li>
                ))}
              </ul>
            )}
            <p className="mt-2 text-xs text-gray-500">
              GIF, JPEG, PNG, or WebP. The server verifies each upload.
            </p>
          </div>
          <div>
            <label
              className="mb-2 block text-sm font-medium text-gray-900"
              htmlFor="request-audio"
            >
              Audio (optional)
            </label>
            <input
              accept=".flac,.m4a,.mp3,.ogg,.wav,.webm,audio/*"
              className="block w-full text-sm text-gray-700 file:mr-3 file:rounded-lg file:border-0 file:bg-gray-100 file:px-3 file:py-2 file:text-sm file:font-semibold file:text-gray-800 hover:file:bg-gray-200"
              id="request-audio"
              name="audio"
              onChange={(event) => {
                setAudio(event.currentTarget.files?.[0] ?? null);
                setValidationError(null);
              }}
              ref={audioInput}
              type="file"
            />
            {audio && (
              <p className="mt-2 text-xs text-gray-600">
                {audio.name} · {formatFileSize(audio.size)}
              </p>
            )}
            <p className="mt-2 text-xs text-gray-500">
              MP3, M4A, OGG, WAV, WebM, or FLAC.
            </p>
          </div>
        </div>

        {validationError && (
          <p className="text-sm text-red-700" role="alert">
            {validationError}
          </p>
        )}
        {successMessage && (
          <p
            className="rounded-xl border border-green-200 bg-green-50 p-3 text-sm text-green-900"
            role="status"
          >
            {successMessage}
          </p>
        )}

        <button
          className="rounded-xl bg-gray-950 px-5 py-3 text-sm font-semibold text-white hover:bg-gray-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-green-700 disabled:cursor-wait disabled:opacity-60"
          disabled={
            createRequest.isPending ||
            (Boolean(professional) &&
              (addressesQuery.isPending ||
                addressesQuery.isError ||
                addressesQuery.data?.length === 0 ||
                professional?.services.length === 0))
          }
          type="submit"
        >
          {createRequest.isPending ? "Submitting request…" : "Submit request"}
        </button>
      </form>
    </section>
  );
}
