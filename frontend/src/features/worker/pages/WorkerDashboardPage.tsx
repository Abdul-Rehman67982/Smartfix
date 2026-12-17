import { useQuery } from "@tanstack/react-query";
import { useCallback, useState } from "react";

import {
  availableServiceRequestsApiV1WorkerRequestsGet,
  myAssignedRequestsApiV1WorkerRequestsMyGet,
} from "../../../api/generated/worker-service-requests/worker-service-requests";
import ErrorState from "../../../components/common/ErrorState";
import LoadingState from "../../../components/common/LoadingState";
import { useAuth } from "../../auth/AuthProvider";
import { formatDate } from "../../customer/customer-utils";
import WorkerRequestCard from "../components/WorkerRequestCard";
import WorkerRequestDetailsPanel from "../components/WorkerRequestDetailsPanel";
import WorkerVerificationPanel from "../components/WorkerVerificationPanel";
import { useWorkerRequestActions } from "../hooks/useWorkerRequestActions";
import {
  assignedWorkerRequestsQueryKey,
  availableWorkerRequestsQueryKey,
  getWorkerErrorMessage,
} from "../worker-utils";

export default function WorkerDashboardPage() {
  const { user } = useAuth();
  const [selectedRequestId, setSelectedRequestId] = useState<string | null>(
    null,
  );
  const closeHiddenRequest = useCallback((requestId: string) => {
    setSelectedRequestId((current) =>
      current === requestId ? null : current,
    );
  }, []);
  const actions = useWorkerRequestActions({
    onRequestHidden: closeHiddenRequest,
  });
  const availableQuery = useQuery({
    queryKey: availableWorkerRequestsQueryKey,
    queryFn: () => availableServiceRequestsApiV1WorkerRequestsGet(),
  });
  const assignedQuery = useQuery({
    queryKey: assignedWorkerRequestsQueryKey,
    queryFn: () => myAssignedRequestsApiV1WorkerRequestsMyGet(),
  });
  const availableRequests = availableQuery.data ?? [];
  const assignedRequests = assignedQuery.data ?? [];
  const selectedIsAssigned = assignedRequests.some(
    (request) => request.id === selectedRequestId,
  );
  const selectedIsAvailable = availableRequests.some(
    (request) => request.id === selectedRequestId,
  );

  return (
    <div className="space-y-8">
      <header className="rounded-3xl bg-gray-950 px-6 py-8 text-white sm:px-9 sm:py-10">
        <p className="text-sm font-semibold text-green-300">
          Worker workspace
        </p>
        <h1 className="mt-2 text-3xl font-bold tracking-tight sm:text-4xl">
          Welcome back
        </h1>
        <p className="mt-3 break-all text-sm leading-6 text-gray-300 sm:text-base">
          {user?.email ?? "Review available service requests and manage your work."}
        </p>
        {user?.created_at && (
          <p className="mt-2 text-xs text-gray-400">
            Account created {formatDate(user.created_at)}
          </p>
        )}
      </header>

      <WorkerVerificationPanel />

      {actions.feedback && (
        <p
          className={
            actions.feedback.kind === "success"
              ? "rounded-xl border border-green-200 bg-green-50 p-4 text-sm text-green-900"
              : "rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800"
          }
          role={actions.feedback.kind === "success" ? "status" : "alert"}
        >
          {actions.feedback.message}
        </p>
      )}

      <section
        aria-labelledby="available-requests-heading"
        className="space-y-5"
      >
        <div>
          <p className="text-sm font-semibold text-green-800">Find work</p>
          <h2
            className="mt-1 text-2xl font-bold tracking-tight text-gray-950"
            id="available-requests-heading"
          >
            Available requests
          </h2>
        </div>
        {availableQuery.isPending ? (
          <div className="rounded-2xl border border-gray-200 p-6">
            <LoadingState label="Loading available requests" />
          </div>
        ) : availableQuery.isError ? (
          <div className="space-y-3">
            <ErrorState
              title="Available requests couldn’t be loaded"
              message={getWorkerErrorMessage(availableQuery.error, "load")}
            />
            <button
              className="rounded-xl border border-gray-300 px-4 py-2 text-sm font-semibold text-gray-800 hover:bg-gray-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-green-700"
              onClick={() => void availableQuery.refetch()}
              type="button"
            >
              Retry available requests
            </button>
          </div>
        ) : availableRequests.length === 0 ? (
          <div className="rounded-2xl border border-dashed border-gray-300 bg-gray-50 p-6">
            <h3 className="font-semibold text-gray-900">
              No available requests
            </h3>
            <p className="mt-1 text-sm text-gray-600">
              There are no pending requests currently available to your account.
            </p>
          </div>
        ) : (
          <ul className="space-y-3">
            {availableRequests.map((request) => (
              <li key={request.id}>
                <WorkerRequestCard
                  isBusy={actions.isPending}
                  isDetailsOpen={selectedRequestId === request.id}
                  onAccept={actions.accept}
                  onHide={actions.hide}
                  onStart={actions.start}
                  onSubmitCompletion={actions.submitCompletion}
                  onToggleDetails={(requestId) =>
                    setSelectedRequestId((current) =>
                      current === requestId ? null : requestId,
                    )
                  }
                  pendingAction={actions.pendingAction}
                  request={request}
                  section="available"
                />
              </li>
            ))}
          </ul>
        )}
      </section>

      <section
        aria-labelledby="assigned-requests-heading"
        className="space-y-5"
      >
        <div>
          <p className="text-sm font-semibold text-green-800">Your workload</p>
          <h2
            className="mt-1 text-2xl font-bold tracking-tight text-gray-950"
            id="assigned-requests-heading"
          >
            Assigned requests
          </h2>
        </div>
        {assignedQuery.isPending ? (
          <div className="rounded-2xl border border-gray-200 p-6">
            <LoadingState label="Loading assigned requests" />
          </div>
        ) : assignedQuery.isError ? (
          <div className="space-y-3">
            <ErrorState
              title="Assigned requests couldn’t be loaded"
              message={getWorkerErrorMessage(assignedQuery.error, "load")}
            />
            <button
              className="rounded-xl border border-gray-300 px-4 py-2 text-sm font-semibold text-gray-800 hover:bg-gray-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-green-700"
              onClick={() => void assignedQuery.refetch()}
              type="button"
            >
              Retry assigned requests
            </button>
          </div>
        ) : assignedRequests.length === 0 ? (
          <div className="rounded-2xl border border-dashed border-gray-300 bg-gray-50 p-6">
            <h3 className="font-semibold text-gray-900">
              No assigned requests
            </h3>
            <p className="mt-1 text-sm text-gray-600">
              Requests you accept will appear here.
            </p>
          </div>
        ) : (
          <ul className="space-y-3">
            {assignedRequests.map((request) => (
              <li key={request.id}>
                <WorkerRequestCard
                  isBusy={actions.isPending}
                  isDetailsOpen={selectedRequestId === request.id}
                  onAccept={actions.accept}
                  onHide={actions.hide}
                  onStart={actions.start}
                  onSubmitCompletion={actions.submitCompletion}
                  onToggleDetails={(requestId) =>
                    setSelectedRequestId((current) =>
                      current === requestId ? null : requestId,
                    )
                  }
                  pendingAction={actions.pendingAction}
                  request={request}
                  section="assigned"
                />
              </li>
            ))}
          </ul>
        )}
      </section>

      {selectedRequestId && (selectedIsAvailable || selectedIsAssigned) && (
        <WorkerRequestDetailsPanel
          isAssigned={selectedIsAssigned}
          onClose={() => setSelectedRequestId(null)}
          requestId={selectedRequestId}
        />
      )}
    </div>
  );
}
