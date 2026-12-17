import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";

import {
  myServiceRequestsApiV1RequestsMyGet,
} from "../../../api/generated/service-requests/service-requests";
import { ServiceRequestStatus } from "../../../api/generated/models";
import ErrorState from "../../../components/common/ErrorState";
import LoadingState from "../../../components/common/LoadingState";
import {
  customerRequestsQueryKey,
  formatDate,
  getCustomerErrorMessage,
} from "../customer-utils";
import RequestDetailsPanel from "./RequestDetailsPanel";
import RequestStatusBadge from "./RequestStatusBadge";

interface CustomerRequestsPanelProps {
  newlyCreatedRequestId: string | null;
  onRebook: (description: string) => void;
}

export default function CustomerRequestsPanel({
  newlyCreatedRequestId,
  onRebook,
}: CustomerRequestsPanelProps) {
  const [selectedRequestId, setSelectedRequestId] = useState<string | null>(
    newlyCreatedRequestId,
  );
  useEffect(() => {
    if (newlyCreatedRequestId) {
      setSelectedRequestId(newlyCreatedRequestId);
    }
  }, [newlyCreatedRequestId]);

  const requestsQuery = useQuery({
    queryKey: customerRequestsQueryKey,
    queryFn: myServiceRequestsApiV1RequestsMyGet,
  });

  return (
    <section
      aria-labelledby="customer-requests-heading"
      className="space-y-5"
    >
      <div>
        <p className="text-sm font-semibold text-green-800">Your activity</p>
        <h2
          className="mt-1 text-2xl font-bold tracking-tight text-gray-950"
          id="customer-requests-heading"
        >
          Service requests
        </h2>
      </div>

      {requestsQuery.isPending ? (
        <div className="rounded-2xl border border-gray-200 p-6">
          <LoadingState label="Loading your service requests" />
        </div>
      ) : requestsQuery.isError ? (
        <div className="space-y-3">
          <ErrorState
            title="Your requests couldn’t be loaded"
            message={getCustomerErrorMessage(requestsQuery.error, "load")}
          />
          <button
            className="rounded-xl border border-gray-300 px-4 py-2 text-sm font-semibold text-gray-800 hover:bg-gray-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-green-700"
            onClick={() => void requestsQuery.refetch()}
            type="button"
          >
            Retry
          </button>
        </div>
      ) : requestsQuery.data.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-gray-300 bg-gray-50 p-6">
          <h3 className="font-semibold text-gray-900">No requests yet</h3>
          <p className="mt-1 text-sm text-gray-600">
            Create a service request and it will appear here.
          </p>
        </div>
      ) : (
        <ul className="space-y-3">
          {requestsQuery.data.map((request) => (
            <li
              className="rounded-2xl border border-gray-200 bg-white p-4 shadow-sm sm:p-5"
              key={request.id}
            >
              <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-start">
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-3">
                    <RequestStatusBadge status={request.status} />
                    <time
                      className="text-xs text-gray-500"
                      dateTime={request.created_at}
                    >
                      {formatDate(request.created_at)}
                    </time>
                  </div>
                  <p className="mt-3 line-clamp-3 whitespace-pre-wrap text-sm leading-6 text-gray-800">
                    {request.description}
                  </p>
                  <p className="mt-2 text-xs text-gray-500">
                    {request.images?.length ?? 0} image
                    {(request.images?.length ?? 0) === 1 ? "" : "s"}
                    {request.has_audio ? " · Audio attached" : ""}
                  </p>
                  {request.status === ServiceRequestStatus.completed && (
                    <button
                      className="mt-3 rounded-lg border border-green-800 px-3 py-2 text-sm font-semibold text-green-900 hover:bg-green-50"
                      onClick={() => onRebook(request.description)}
                      type="button"
                    >
                      Request this service again
                    </button>
                  )}
                </div>
                <button
                  aria-expanded={selectedRequestId === request.id}
                  className="shrink-0 rounded-xl border border-gray-300 px-4 py-2 text-sm font-semibold text-gray-800 hover:bg-gray-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-green-700"
                  onClick={() =>
                    setSelectedRequestId((current) =>
                      current === request.id ? null : request.id,
                    )
                  }
                  type="button"
                >
                  {selectedRequestId === request.id
                    ? "Hide details"
                    : "View details"}
                </button>
              </div>
            </li>
          ))}
        </ul>
      )}

      {selectedRequestId && (
        <RequestDetailsPanel
          onClose={() => setSelectedRequestId(null)}
          requestId={selectedRequestId}
        />
      )}
    </section>
  );
}
