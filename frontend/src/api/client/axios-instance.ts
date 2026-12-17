import axios, {
  type AxiosError,
  type AxiosRequestConfig,
  type InternalAxiosRequestConfig,
} from "axios";

import { getCsrfToken, setCsrfToken } from "./csrf";

const mutatingMethods = new Set(["POST", "PUT", "PATCH", "DELETE"]);
export const AUTH_SESSION_EXPIRED_EVENT = "smartfix:session-expired";

export const apiClient = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || "/",
  withCredentials: true,
  headers: {
    Accept: "application/json",
  },
});

apiClient.interceptors.request.use((config) => {
  const csrfToken = getCsrfToken();
  if (csrfToken && config.method && mutatingMethods.has(config.method.toUpperCase())) {
    config.headers.set("X-CSRF-Token", csrfToken);
  }
  return config;
});

export function customInstance<T>(
  config: AxiosRequestConfig,
  options?: AxiosRequestConfig,
): Promise<T> {
  return apiClient.request<T>({ ...config, ...options }).then(({ data }) => data);
}

type RetryableRequestConfig = InternalAxiosRequestConfig & {
  _smartfixRetried?: boolean;
};

let refreshInFlight: Promise<void> | null = null;

function refreshSession(): Promise<void> {
  if (!refreshInFlight) {
    refreshInFlight = apiClient
      .post<{ csrf_token: string }>("/api/v1/auth/refresh")
      .then(({ data }) => {
        setCsrfToken(data.csrf_token);
      })
      .finally(() => {
        refreshInFlight = null;
      });
  }
  return refreshInFlight;
}

function isAuthenticationEndpoint(url: string | undefined): boolean {
  return url?.includes("/api/v1/auth/") ?? false;
}

function notifySessionExpired(): void {
  setCsrfToken(null);
  if (typeof window !== "undefined") {
    window.dispatchEvent(new Event(AUTH_SESSION_EXPIRED_EVENT));
  }
}

apiClient.interceptors.response.use(
  (response) => response,
  async (error: AxiosError) => {
    const config = error.config as RetryableRequestConfig | undefined;
    if (
      error.response?.status !== 401 ||
      !config ||
      config._smartfixRetried ||
      isAuthenticationEndpoint(config.url)
    ) {
      return Promise.reject(error);
    }

    config._smartfixRetried = true;
    if (!getCsrfToken()) {
      notifySessionExpired();
      return Promise.reject(error);
    }

    try {
      await refreshSession();
      return await apiClient.request(config);
    } catch (refreshError) {
      notifySessionExpired();
      return Promise.reject(refreshError);
    }
  },
);

export type ErrorType<Error> = AxiosError<Error>;
export type BodyType<BodyData> = BodyData;
