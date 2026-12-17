import { normalizeApiError } from "../../api/client/errors";

export const availableWorkerRequestsQueryKey = [
  "worker",
  "available-requests",
] as const;
export const assignedWorkerRequestsQueryKey = [
  "worker",
  "assigned-requests",
] as const;

export type WorkerRequestAction =
  | "accept"
  | "hide"
  | "start"
  | "submit completion"
  | "verification";

export function getWorkerErrorMessage(
  error: unknown,
  action: WorkerRequestAction | "load",
): string {
  const { status } = normalizeApiError(error);

  if (status === 401) {
    return "Your session may have expired. Sign in again to continue.";
  }
  if (status === 403) {
    return "Your worker account isn’t allowed to perform this action.";
  }
  if (status === 404) {
    return "This request is no longer available or assigned to you.";
  }
  if (status === 409) {
    if (action === "verification") {
      return "Your verification status changed. Refresh the status before trying again.";
    }
    return "The request status changed. Refresh the list before trying again.";
  }
  if (status === 503) {
    return "SmartFix is temporarily unavailable. Please try again shortly.";
  }
  if (status === 422) {
    if (action === "verification") {
      return "The verification documents could not be processed. Check the file types and try again.";
    }
    return "The request could not be processed. Refresh and try again.";
  }
  if (status === undefined) {
    return "We couldn’t connect to SmartFix. Check your connection and try again.";
  }

  if (action === "load") {
    return "We couldn’t load these service requests. Please try again.";
  }
  if (action === "verification") {
    return "We couldn’t submit your verification documents. Please try again.";
  }
  return "We couldn’t update this request. Please try again.";
}
