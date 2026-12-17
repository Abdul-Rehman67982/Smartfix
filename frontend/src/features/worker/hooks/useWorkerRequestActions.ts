import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import {
  acceptServiceRequestApiV1WorkerRequestsRequestIdAcceptPost,
  rejectServiceRequestApiV1WorkerRequestsRequestIdRejectPost,
} from "../../../api/generated/worker-service-requests/worker-service-requests";
import {
  startServiceRequestApiV1RequestsRequestIdStartPost,
  submitServiceRequestCompletionApiV1RequestsRequestIdSubmitCompletionPost,
} from "../../../api/generated/service-requests/service-requests";
import {
  availableWorkerRequestsQueryKey,
  assignedWorkerRequestsQueryKey,
  getWorkerErrorMessage,
  type WorkerRequestAction,
} from "../worker-utils";

type PendingAction = {
  action: WorkerRequestAction;
  requestId: string;
};

interface WorkerRequestActionsOptions {
  onRequestHidden: (requestId: string) => void;
}

export function useWorkerRequestActions({
  onRequestHidden,
}: WorkerRequestActionsOptions) {
  const queryClient = useQueryClient();
  const [feedback, setFeedback] = useState<{
    kind: "success" | "error";
    message: string;
  } | null>(null);

  async function refreshRequestData(requestId: string) {
    await Promise.all([
      queryClient.invalidateQueries({
        queryKey: availableWorkerRequestsQueryKey,
      }),
      queryClient.invalidateQueries({
        queryKey: assignedWorkerRequestsQueryKey,
      }),
      queryClient.invalidateQueries({
        queryKey: ["worker", "request", requestId],
      }),
      queryClient.invalidateQueries({
        queryKey: ["worker", "request-history", requestId],
      }),
    ]);
  }

  function onActionError(
    error: unknown,
    action: WorkerRequestAction,
    requestId: string,
  ) {
    void refreshRequestData(requestId);
    setFeedback({
      kind: "error",
      message: getWorkerErrorMessage(error, action),
    });
  }

  const acceptMutation = useMutation({
    mutationFn: (requestId: string) =>
      acceptServiceRequestApiV1WorkerRequestsRequestIdAcceptPost(requestId),
    onMutate: () => setFeedback(null),
    onSuccess: async (request) => {
      await refreshRequestData(request.id);
      setFeedback({
        kind: "success",
        message: "Request accepted and added to your assigned work.",
      });
    },
    onError: (error, requestId) => onActionError(error, "accept", requestId),
  });

  const hideMutation = useMutation({
    mutationFn: (requestId: string) =>
      rejectServiceRequestApiV1WorkerRequestsRequestIdRejectPost(requestId),
    onMutate: () => setFeedback(null),
    onSuccess: async (request) => {
      onRequestHidden(request.id);
      await refreshRequestData(request.id);
      setFeedback({
        kind: "success",
        message: "Request hidden from your available list. Its status is unchanged.",
      });
    },
    onError: (error, requestId) => onActionError(error, "hide", requestId),
  });

  const startMutation = useMutation({
    mutationFn: (requestId: string) =>
      startServiceRequestApiV1RequestsRequestIdStartPost(requestId),
    onMutate: () => setFeedback(null),
    onSuccess: async (request) => {
      await refreshRequestData(request.id);
      setFeedback({
        kind: "success",
        message: "Work started.",
      });
    },
    onError: (error, requestId) => onActionError(error, "start", requestId),
  });

  const submitCompletionMutation = useMutation({
    mutationFn: (requestId: string) =>
      submitServiceRequestCompletionApiV1RequestsRequestIdSubmitCompletionPost(
        requestId,
      ),
    onMutate: () => setFeedback(null),
    onSuccess: async (request) => {
      await refreshRequestData(request.id);
      setFeedback({
        kind: "success",
        message: "Completion submitted for customer confirmation.",
      });
    },
    onError: (error, requestId) =>
      onActionError(error, "submit completion", requestId),
  });

  const pendingAction: PendingAction | null = acceptMutation.isPending
    ? { action: "accept", requestId: acceptMutation.variables }
    : hideMutation.isPending
      ? { action: "hide", requestId: hideMutation.variables }
      : startMutation.isPending
        ? { action: "start", requestId: startMutation.variables }
        : submitCompletionMutation.isPending
          ? {
              action: "submit completion",
              requestId: submitCompletionMutation.variables,
            }
          : null;

  return {
    feedback,
    clearFeedback: () => setFeedback(null),
    pendingAction,
    isPending: pendingAction !== null,
    accept: (requestId: string) => acceptMutation.mutate(requestId),
    hide: (requestId: string) => hideMutation.mutate(requestId),
    start: (requestId: string) => startMutation.mutate(requestId),
    submitCompletion: (requestId: string) =>
      submitCompletionMutation.mutate(requestId),
  };
}
