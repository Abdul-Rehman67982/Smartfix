import { normalizeApiError } from "../../api/client/errors";
import {
  ServiceRequestStatus,
  type ServiceRequestStatus as ServiceRequestStatusValue,
} from "../../api/generated/models";

export const customerRequestsQueryKey = ["customer", "requests"] as const;

const statusLabels: Record<ServiceRequestStatusValue, string> = {
  [ServiceRequestStatus.pending]: "Pending",
  [ServiceRequestStatus.accepted]: "Accepted",
  [ServiceRequestStatus.in_progress]: "In progress",
  [ServiceRequestStatus.completion_submitted]: "Completion submitted",
  [ServiceRequestStatus.completed]: "Completed",
  [ServiceRequestStatus.cancelled]: "Cancelled",
};

const statusClasses: Record<ServiceRequestStatusValue, string> = {
  [ServiceRequestStatus.pending]: "border-amber-200 bg-amber-50 text-amber-900",
  [ServiceRequestStatus.accepted]: "border-blue-200 bg-blue-50 text-blue-900",
  [ServiceRequestStatus.in_progress]: "border-blue-200 bg-blue-50 text-blue-900",
  [ServiceRequestStatus.completion_submitted]:
    "border-violet-200 bg-violet-50 text-violet-900",
  [ServiceRequestStatus.completed]: "border-green-200 bg-green-50 text-green-900",
  [ServiceRequestStatus.cancelled]: "border-gray-200 bg-gray-50 text-gray-700",
};

const imageContentTypes: Record<string, string> = {
  ".gif": "image/gif",
  ".jpeg": "image/jpeg",
  ".jpg": "image/jpeg",
  ".png": "image/png",
  ".webp": "image/webp",
};

const audioContentTypes: Record<string, readonly string[]> = {
  ".flac": ["audio/flac", "audio/x-flac"],
  ".m4a": ["audio/mp4", "audio/x-m4a", "audio/m4a"],
  ".mp3": ["audio/mpeg", "audio/mp3"],
  ".ogg": ["audio/ogg", "application/ogg"],
  ".wav": ["audio/wav", "audio/x-wav", "audio/wave"],
  ".webm": ["audio/webm"],
};

export function getStatusLabel(status: ServiceRequestStatusValue): string {
  return statusLabels[status];
}

export function getStatusClasses(status: ServiceRequestStatusValue): string {
  return statusClasses[status];
}

export function formatDate(value: string): string {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return "Date unavailable";
  }
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(date);
}

export function formatFileSize(bytes: number): string {
  if (bytes < 1024) {
    return `${bytes} B`;
  }
  if (bytes < 1024 * 1024) {
    return `${(bytes / 1024).toFixed(1)} KB`;
  }
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function extensionOf(file: File): string {
  const separator = file.name.lastIndexOf(".");
  return separator < 0 ? "" : file.name.slice(separator).toLowerCase();
}

export function getUploadValidationMessage(
  images: File[],
  audio: File | null,
): string | null {
  for (const image of images) {
    const expectedContentType = imageContentTypes[extensionOf(image)];
    if (!expectedContentType || image.type.toLowerCase() !== expectedContentType) {
      return "Images must be GIF, JPEG, PNG, or WebP files with a matching file type.";
    }
    if (image.size === 0) {
      return "Selected image files cannot be empty.";
    }
  }

  if (audio) {
    const supportedTypes = audioContentTypes[extensionOf(audio)];
    if (!supportedTypes || !supportedTypes.includes(audio.type.toLowerCase())) {
      return "Audio must be MP3, M4A, OGG, WAV, WebM, or FLAC with a matching file type.";
    }
    if (audio.size === 0) {
      return "The selected audio file cannot be empty.";
    }
  }

  return null;
}

export function getCustomerErrorMessage(
  error: unknown,
  action: "load" | "create" | "update" | "confirm",
): string {
  const { status } = normalizeApiError(error);

  if (status === 401) {
    return "Your session may have expired. Sign in again to continue.";
  }
  if (status === 403) {
    return "You don’t have permission to access this information.";
  }
  if (status === 404) {
    return "This information is no longer available.";
  }
  if (status === 409) {
    return "This request conflicts with its current status. Refresh and try again.";
  }
  if (status === 413) {
    return "An attachment is too large. Choose a smaller file and try again.";
  }
  if (status === 415 || status === 422) {
    return "Check the description and attachment types, then try again.";
  }
  if (status === 503) {
    return "SmartFix is temporarily unavailable. Please try again shortly.";
  }
  if (status === undefined) {
    return "We couldn’t connect to SmartFix. Check your connection and try again.";
  }

  switch (action) {
    case "load":
      return "We couldn’t load your service requests. Please try again.";
    case "create":
      return "We couldn’t create your service request. Please try again.";
    case "update":
      return "We couldn’t update your profile. Please try again.";
    case "confirm":
      return "We couldn’t confirm completion. Please try again.";
  }
}
