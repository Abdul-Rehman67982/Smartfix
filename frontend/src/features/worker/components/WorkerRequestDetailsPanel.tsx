import { useQuery } from "@tanstack/react-query";

import type {
  RequestStatusHistoryRead,
  ServiceRequestRead,
} from "../../../api/generated/models";
import {
  getServiceRequestApiV1RequestsRequestIdGet,
  getServiceRequestHistoryApiV1RequestsRequestIdHistoryGet,
} from "../../../api/generated/service-requests/service-requests";
import ErrorState from "../../../components/common/ErrorState";
import LoadingState from "../../../components/common/LoadingState";
import RequestStatusBadge from "../../customer/components/RequestStatusBadge";
import {
  formatDate,
  formatFileSize,
  getStatusLabel,
} from "../../customer/customer-utils";
import { getWorkerErrorMessage } from "../worker-utils";

interface WorkerRequestDetailsPanelProps {
  requestId: string;
  isAssigned: boolean;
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

export default function WorkerRequestDetailsPanel({
  requestId,
  isAssigned,
  onClose,
}: WorkerRequestDetailsPanelProps) {
  const requestQuery = useQuery({
    queryKey: ["worker", "request", requestId],
    queryFn: () => getServiceRequestApiV1RequestsRequestIdGet(requestId),
  });
  const historyQuery = useQuery({
    queryKey: ["worker", "request-history", requestId],
    queryFn: () =>
      getServiceRequestHistoryApiV1RequestsRequestIdHistoryGet(requestId),
    enabled: isAssigned,
  });

  return (
    <section
      aria-labelledby="worker-request-details-heading"
      className="rounded-2xl border border-gray-200 bg-gray-50 p-5 sm:p-7"
    >
      <div className="flex items-start justify-between gap-4">
        <div>
          <p className="text-sm font-semibold text-green-800">Request details</p>
          <h2
            className="mt-1 text-xl font-bold tracking-tight text-gray-950"
            id="worker-request-details-heading"
          >
            Service request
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
            message={getWorkerErrorMessage(requestQuery.error, "load")}
          />
          <button
            className="rounded-lg border border-gray-300 px-4 py-2 text-sm font-semibold hover:bg-white"
            onClick={() => void requestQuery.refetch()}
            type="button"
          >
            Retry details
          </button>
        </div>
      ) : (
        <RequestDetails request={requestQuery.data} />
      )}

      <div className="mt-7 border-t border-gray-200 pt-6">
        <h3 className="text-base font-semibold text-gray-950">
          Status history
        </h3>
        {!isAssigned ? (
          <p className="mt-3 text-sm text-gray-600">
            History is available after the request is assigned to you.
          </p>
        ) : historyQuery.isPending ? (
          <div className="mt-4">
            <LoadingState label="Loading status history" />
          </div>
        ) : historyQuery.isError ? (
          <div className="mt-4 space-y-3">
            <ErrorState
              title="History unavailable"
              message={getWorkerErrorMessage(historyQuery.error, "load")}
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

function RequestDetails({ request }: { request: ServiceRequestRead }) {
  return (
    <div className="mt-6 space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <RequestStatusBadge status={request.status} />
        <time className="text-sm text-gray-500" dateTime={request.created_at}>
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
      <p className="rounded-xl border border-gray-200 bg-white p-3 text-xs leading-5 text-gray-600">
        Customer contact details are not included in the available request
        response.
      </p>
    </div>
  );
}
