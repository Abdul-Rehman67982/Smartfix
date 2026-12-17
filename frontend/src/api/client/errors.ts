import axios from "axios";

type ValidationErrorDetail = {
  field: string;
  message: string;
  type: string;
};

type BackendErrorDetails =
  | Record<string, string>
  | ValidationErrorDetail[];

export interface BackendErrorEnvelope {
  error?: {
    code?: string;
    message?: string;
    details?: BackendErrorDetails;
  };
  path?: string;
}

export interface ApiFailure {
  status: number | undefined;
  code: string;
  message: string;
  details: BackendErrorDetails;
}

export function normalizeApiError(error: unknown): ApiFailure {
  if (axios.isAxiosError<BackendErrorEnvelope>(error)) {
    const body = error.response?.data;
    return {
      status: error.response?.status,
      code: body?.error?.code ?? "request_failed",
      message: body?.error?.message ?? error.message,
      details: body?.error?.details ?? {},
    };
  }

  if (error instanceof Error) {
    return {
      status: undefined,
      code: "client_error",
      message: error.message,
      details: {},
    };
  }

  return {
    status: undefined,
    code: "unknown_error",
    message: "An unexpected error occurred.",
    details: {},
  };
}
