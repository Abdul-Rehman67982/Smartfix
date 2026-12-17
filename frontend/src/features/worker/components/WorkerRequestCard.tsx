import type {
  ServiceRequestRead,
} from "../../../api/generated/models";
import RequestStatusBadge from "../../customer/components/RequestStatusBadge";
import { formatDate } from "../../customer/customer-utils";
import type { WorkerRequestAction } from "../worker-utils";

interface WorkerRequestCardProps {
  request: ServiceRequestRead;
  section: "available" | "assigned";
  isBusy: boolean;
  pendingAction: {
    action: WorkerRequestAction;
    requestId: string;
  } | null;
  onAccept: (requestId: string) => void;
  onHide: (requestId: string) => void;
  onStart: (requestId: string) => void;
  onSubmitCompletion: (requestId: string) => void;
  onToggleDetails: (requestId: string) => void;
  isDetailsOpen: boolean;
}

export default function WorkerRequestCard({
  request,
  section,
  isBusy,
  pendingAction,
  onAccept,
  onHide,
  onStart,
  onSubmitCompletion,
  onToggleDetails,
  isDetailsOpen,
}: WorkerRequestCardProps) {
  const pendingForRequest =
    pendingAction?.requestId === request.id ? pendingAction.action : null;
  const actionButtonClass =
    "rounded-xl px-4 py-2 text-sm font-semibold focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-green-700 disabled:cursor-wait disabled:opacity-60";

  return (
    <article className="rounded-2xl border border-gray-200 bg-white p-4 shadow-sm sm:p-5">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-start">
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-3">
            <RequestStatusBadge status={request.status} />
            <time className="text-xs text-gray-500" dateTime={request.created_at}>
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
        </div>

        <button
          aria-expanded={isDetailsOpen}
          className={`${actionButtonClass} shrink-0 border border-gray-300 text-gray-800 hover:bg-gray-50`}
          onClick={() => onToggleDetails(request.id)}
          type="button"
        >
          {isDetailsOpen ? "Hide details" : "View details"}
        </button>
      </div>

      <div className="mt-4 flex flex-wrap gap-2 border-t border-gray-100 pt-4">
        {section === "available" ? (
          <>
            <button
              className={`${actionButtonClass} bg-gray-950 text-white hover:bg-gray-800`}
              disabled={isBusy}
              onClick={() => onAccept(request.id)}
              type="button"
            >
              {pendingForRequest === "accept" ? "Accepting…" : "Accept request"}
            </button>
            <button
              className={`${actionButtonClass} border border-gray-300 text-gray-700 hover:bg-gray-50`}
              disabled={isBusy}
              onClick={() => onHide(request.id)}
              type="button"
            >
              {pendingForRequest === "hide" ? "Hiding…" : "Hide request"}
            </button>
          </>
        ) : request.status === "accepted" ? (
          <button
            className={`${actionButtonClass} bg-gray-950 text-white hover:bg-gray-800`}
            disabled={isBusy}
            onClick={() => onStart(request.id)}
            type="button"
          >
            {pendingForRequest === "start" ? "Starting…" : "Start work"}
          </button>
        ) : request.status === "in_progress" ? (
          <button
            className={`${actionButtonClass} bg-gray-950 text-white hover:bg-gray-800`}
            disabled={isBusy}
            onClick={() => onSubmitCompletion(request.id)}
            type="button"
          >
            {pendingForRequest === "submit completion"
              ? "Submitting…"
              : "Submit completion"}
          </button>
        ) : request.status === "completion_submitted" ? (
          <p className="self-center text-sm text-gray-600">
            Waiting for the customer to confirm completion.
          </p>
        ) : request.status === "completed" ? (
          <p className="self-center text-sm text-gray-600">
            The customer confirmed completion.
          </p>
        ) : null}
      </div>
    </article>
  );
}
