import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";

import type {
  RequestStatusHistoryRead,
  ServiceRequestRead,
} from "../../../api/generated/models";
import { ServiceRequestStatus } from "../../../api/generated/models";
import {
  confirmServiceRequestCompletionApiV1RequestsRequestIdConfirmCompletionPost,
  getReviewForServiceRequestApiV1RequestsRequestIdReviewGet,
  getServiceRequestApiV1RequestsRequestIdGet,
  getServiceRequestHistoryApiV1RequestsRequestIdHistoryGet,
  reviewCompletedServiceRequestApiV1RequestsRequestIdReviewPost,
} from "../../../api/generated/service-requests/service-requests";
import type { ProfessionalReviewCreate } from "../../../api/generated/models";
import ErrorState from "../../../components/common/ErrorState";
import LoadingState from "../../../components/common/LoadingState";
import {
  formatDate,
  formatFileSize,
  getCustomerErrorMessage,
  getStatusLabel,
} from "../customer-utils";
import { getMarketplaceErrorMessage } from "../marketplace-utils";
import RequestStatusBadge from "./RequestStatusBadge";

interface RequestDetailsPanelProps {
  requestId: string;
  onClose: () => void;
}

function orderedHistory(
  history: RequestStatusHistoryRead[],
): RequestStatusHistoryRead[] {
  return [...history].sort(
    (left, right) =>
      new Date(left.created_at).getTime() - new Date(right.created_at).getTime(),
  );
}

export default function RequestDetailsPanel({
  requestId,
  onClose,
}: RequestDetailsPanelProps) {
  const queryClient = useQueryClient();
  const confirmationMutation = useMutation({
    mutationFn: () =>
      confirmServiceRequestCompletionApiV1RequestsRequestIdConfirmCompletionPost(
        requestId,
      ),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({
          queryKey: ["customer", "requests"],
        }),
        queryClient.invalidateQueries({
          queryKey: ["customer", "request", requestId],
        }),
        queryClient.invalidateQueries({
          queryKey: ["customer", "request-history", requestId],
        }),
      ]);
    },
  });
  const requestQuery = useQuery({
    queryKey: ["customer", "request", requestId],
    queryFn: () => getServiceRequestApiV1RequestsRequestIdGet(requestId),
  });
  const historyQuery = useQuery({
    queryKey: ["customer", "request-history", requestId],
    queryFn: () =>
      getServiceRequestHistoryApiV1RequestsRequestIdHistoryGet(requestId),
  });

  return (
    <section
      aria-labelledby="request-details-heading"
      className="rounded-2xl border border-gray-200 bg-gray-50 p-5 sm:p-7"
    >
      <div className="flex items-start justify-between gap-4">
        <div>
          <p className="text-sm font-semibold text-green-800">Request details</p>
          <h2
            className="mt-1 text-xl font-bold tracking-tight text-gray-950"
            id="request-details-heading"
          >
            Your service request
          </h2>
        </div>
        <button
          aria-label="Close request details"
          className="rounded-lg border border-gray-300 px-3 py-2 text-sm font-semibold text-gray-700 hover:bg-white focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-green-700"
          onClick={onClose}
          type="button"
        >
          Close
        </button>
      </div>

      {requestQuery.isPending ? (
        <div className="mt-6">
          <LoadingState label="Loading request details" />
        </div>
      ) : requestQuery.isError ? (
        <div className="mt-6 space-y-3">
          <ErrorState
            title="Request details unavailable"
            message={getCustomerErrorMessage(requestQuery.error, "load")}
          />
          <button
            className="rounded-lg border border-gray-300 px-4 py-2 text-sm font-semibold hover:bg-white"
            onClick={() => void requestQuery.refetch()}
            type="button"
          >
            Retry
          </button>
        </div>
      ) : (
        <>
          <RequestDetails request={requestQuery.data} />
          {requestQuery.data.status === ServiceRequestStatus.completed &&
            requestQuery.data.worker && (
              <CustomerReviewForm
                requestId={requestId}
                workerName={requestQuery.data.worker.full_name}
              />
            )}
          {requestQuery.data.status ===
            ServiceRequestStatus.completion_submitted && (
              <div className="mt-5 space-y-3">
                <p className="text-sm text-gray-700">
                  The worker submitted completion. Confirm once the work is
                  finished to your satisfaction.
                </p>
                <button
                  className="rounded-xl bg-green-800 px-4 py-2.5 text-sm font-semibold text-white hover:bg-green-900 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-green-700 disabled:cursor-wait disabled:opacity-60"
                  disabled={confirmationMutation.isPending}
                  onClick={() => confirmationMutation.mutate()}
                  type="button"
                >
                  {confirmationMutation.isPending
                    ? "Confirming completion…"
                    : "Confirm completion"}
                </button>
              </div>
            )}
        </>
      )}
      {confirmationMutation.isError && (
        <p className="mt-4 text-sm text-red-700" role="alert">
          {getCustomerErrorMessage(confirmationMutation.error, "confirm")}
        </p>
      )}
      {confirmationMutation.isSuccess && (
        <p className="mt-4 text-sm text-green-800" role="status">
          Completion confirmed.
        </p>
      )}

      <div className="mt-7 border-t border-gray-200 pt-6">
        <h3 className="text-base font-semibold text-gray-950">
          Status history
        </h3>
        {historyQuery.isPending ? (
          <div className="mt-4">
            <LoadingState label="Loading status history" />
          </div>
        ) : historyQuery.isError ? (
          <div className="mt-4 space-y-3">
            <ErrorState
              title="History unavailable"
              message={getCustomerErrorMessage(historyQuery.error, "load")}
            />
            <button
              className="rounded-lg border border-gray-300 px-4 py-2 text-sm font-semibold hover:bg-white"
              onClick={() => void historyQuery.refetch()}
              type="button"
            >
              Retry history
            </button>
          </div>
        ) : historyQuery.data.length === 0 ? (
          <p className="mt-3 text-sm text-gray-600">
            No status history is available yet.
          </p>
        ) : (
          <ol
            aria-label="Request status history"
            className="mt-4 space-y-4 border-l border-gray-300 pl-5"
          >
            {orderedHistory(historyQuery.data).map((entry) => (
              <li className="relative" key={entry.id}>
                <span
                  aria-hidden="true"
                  className="absolute -left-[1.55rem] top-1 size-2.5 rounded-full bg-green-700 ring-4 ring-gray-50"
                />
                <p className="text-sm font-semibold text-gray-900">
                  {entry.previous_status
                    ? `${getStatusLabel(entry.previous_status)} → ${getStatusLabel(entry.new_status)}`
                    : `Request created · ${getStatusLabel(entry.new_status)}`}
                </p>
                <time
                  className="mt-1 block text-xs text-gray-500"
                  dateTime={entry.created_at}
                >
                  {formatDate(entry.created_at)}
                </time>
              </li>
            ))}
          </ol>
        )}
      </div>
    </section>
  );
}

function CustomerReviewForm({
  requestId,
  workerName,
}: {
  requestId: string;
  workerName: string;
}) {
  const queryClient = useQueryClient();
  const [rating, setRating] = useState("5");
  const [comment, setComment] = useState("");
  const reviewQueryKey = ["customer", "request-review", requestId] as const;
  const reviewQuery = useQuery({
    queryKey: reviewQueryKey,
    queryFn: () =>
      getReviewForServiceRequestApiV1RequestsRequestIdReviewGet(requestId),
  });
  const reviewMutation = useMutation({
    mutationFn: (payload: ProfessionalReviewCreate) =>
      reviewCompletedServiceRequestApiV1RequestsRequestIdReviewPost(
        requestId,
        payload,
      ),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: reviewQueryKey }),
        queryClient.invalidateQueries({
          queryKey: ["customer", "requests"],
        }),
        queryClient.invalidateQueries({
          queryKey: ["marketplace", "professional"],
        }),
      ]);
    },
  });

  function submitReview(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const parsedRating = Number(rating);
    if (!Number.isInteger(parsedRating) || parsedRating < 1 || parsedRating > 5) {
      return;
    }
    const payload: ProfessionalReviewCreate = { rating: parsedRating };
    if (comment.trim()) {
      payload.comment = comment.trim();
    }
    reviewMutation.mutate(payload);
  }

  return (
    <section
      aria-labelledby="review-professional-heading"
      className="mt-6 rounded-xl border border-gray-200 bg-white p-4"
    >
      <h3 className="font-semibold text-gray-950" id="review-professional-heading">
        Review {workerName}
      </h3>
      {reviewQuery.isPending ? (
        <p className="mt-2 text-sm text-gray-600">Checking for your review…</p>
      ) : reviewQuery.isError ? (
        <p className="mt-2 text-sm text-red-700" role="alert">
          {getMarketplaceErrorMessage(reviewQuery.error)}
        </p>
      ) : reviewQuery.data ? (
        <p className="mt-2 text-sm text-green-800" role="status">
          You rated this professional {reviewQuery.data.rating} out of 5.
        </p>
      ) : (
        <form className="mt-3 space-y-3" onSubmit={submitReview}>
          <label className="block text-sm font-medium text-gray-800">
            Rating
            <select
              className="mt-1 block w-full max-w-48 rounded-lg border border-gray-300 bg-white px-3 py-2"
              onChange={(event) => setRating(event.currentTarget.value)}
              value={rating}
            >
              {[5, 4, 3, 2, 1].map((score) => (
                <option key={score} value={score}>
                  {score} out of 5
                </option>
              ))}
            </select>
          </label>
          <label className="block text-sm font-medium text-gray-800">
            Comment (optional)
            <textarea
              className="mt-1 block w-full rounded-lg border border-gray-300 px-3 py-2"
              maxLength={2000}
              onChange={(event) => setComment(event.currentTarget.value)}
              rows={3}
              value={comment}
            />
          </label>
          {reviewMutation.isError && (
            <p className="text-sm text-red-700" role="alert">
              {getMarketplaceErrorMessage(reviewMutation.error)}
            </p>
          )}
          <button
            className="rounded-lg bg-gray-950 px-4 py-2 text-sm font-semibold text-white hover:bg-gray-800 disabled:opacity-60"
            disabled={reviewMutation.isPending}
            type="submit"
          >
            {reviewMutation.isPending ? "Submitting review…" : "Submit review"}
          </button>
        </form>
      )}
    </section>
  );
}

function RequestDetails({ request }: { request: ServiceRequestRead }) {
  return (
    <div className="mt-6 space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <RequestStatusBadge status={request.status} />
        <time
          className="text-sm text-gray-500"
          dateTime={request.created_at}
        >
          Created {formatDate(request.created_at)}
        </time>
      </div>
      <p className="whitespace-pre-wrap text-sm leading-6 text-gray-800">
        {request.description}
      </p>
      {request.worker && (
        <p className="text-sm text-gray-700">
          Assigned professional:{" "}
          <span className="font-semibold">{request.worker.full_name}</span>
        </p>
      )}
      {request.images && request.images.length > 0 && (
        <div>
          <h3 className="text-sm font-semibold text-gray-900">Images</h3>
          <ul className="mt-2 space-y-2">
            {request.images.map((image) => (
              <li
                className="rounded-lg border border-gray-200 bg-white px-3 py-2 text-xs text-gray-600"
                key={image.id}
              >
                {image.content_type} · {formatFileSize(image.file_size)} ·{" "}
                {formatDate(image.created_at)}
              </li>
            ))}
          </ul>
        </div>
      )}
      {request.has_audio && (
        <p className="text-sm text-gray-700">Audio attachment included</p>
      )}
    </div>
  );
}
