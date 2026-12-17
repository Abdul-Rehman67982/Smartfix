import type { ServiceRequestStatus } from "../../../api/generated/models";
import {
  getStatusClasses,
  getStatusLabel,
} from "../customer-utils";

interface RequestStatusBadgeProps {
  status: ServiceRequestStatus;
}

export default function RequestStatusBadge({
  status,
}: RequestStatusBadgeProps) {
  return (
    <span
      className={`inline-flex rounded-full border px-3 py-1 text-xs font-semibold ${getStatusClasses(status)}`}
    >
      {getStatusLabel(status)}
    </span>
  );
}
