import {
  AxiosError,
  AxiosHeaders,
  type AxiosAdapter,
  type AxiosResponse,
  type InternalAxiosRequestConfig,
} from "axios";
import { afterEach, describe, expect, it, vi } from "vitest";

import { apiClient } from "./axios-instance";
import { getCsrfToken, setCsrfToken } from "./csrf";
import { confirmServiceRequestCompletionApiV1RequestsRequestIdConfirmCompletionPost } from "../generated/service-requests/service-requests";
import { createServiceRequestApiV1RequestsPost } from "../generated/service-requests/service-requests";

const originalAdapter = apiClient.defaults.adapter;

function response(
  config: InternalAxiosRequestConfig,
  status: number,
  data: unknown,
): AxiosResponse {
  return {
    config,
    data,
    headers: new AxiosHeaders(),
    status,
    statusText: status === 200 ? "OK" : "Unauthorized",
  };
}

function unauthorized(config: InternalAxiosRequestConfig): AxiosError {
  return new AxiosError(
    "Unauthorized",
    "ERR_BAD_REQUEST",
    config,
    undefined,
    response(config, 401, {}),
  );
}

afterEach(() => {
  apiClient.defaults.adapter = originalAdapter;
  setCsrfToken(null);
});

describe("Axios session refresh", () => {
  it("sends customer completion confirmation with credentials and CSRF", async () => {
    setCsrfToken("confirmation-csrf-token");
    const adapter: AxiosAdapter = async (config) => {
      expect(config.url).toBe(
        "/api/v1/requests/00000000-0000-0000-0000-000000000101/confirm-completion",
      );
      expect(config.method).toBe("post");
      expect(config.withCredentials).toBe(true);
      expect(config.headers.get("X-CSRF-Token")).toBe(
        "confirmation-csrf-token",
      );
      return response(config, 200, {
        id: "00000000-0000-0000-0000-000000000101",
        description: "Fix the kitchen tap.",
        status: "completed",
        created_at: "2025-04-03T10:00:00Z",
        updated_at: "2025-04-04T10:00:00Z",
        images: [],
        has_audio: false,
      });
    };
    apiClient.defaults.adapter = adapter;

    await expect(
      confirmServiceRequestCompletionApiV1RequestsRequestIdConfirmCompletionPost(
        "00000000-0000-0000-0000-000000000101",
      ),
    ).resolves.toMatchObject({ status: "completed" });
  });

  it("uses the generated request function to send multipart fields with CSRF", async () => {
    const image = new File(["image bytes"], "issue.png", {
      type: "image/png",
    });
    const audio = new File(["audio bytes"], "issue.mp3", {
      type: "audio/mpeg",
    });
    const capturedPayload: { value: FormData | null } = { value: null };
    setCsrfToken("request-csrf-token");

    const adapter: AxiosAdapter = async (config) => {
      if (!(config.data instanceof FormData)) {
        throw new Error("Expected the generated operation to send FormData.");
      }
      capturedPayload.value = config.data;
      expect(config.url).toBe("/api/v1/requests");
      expect(config.method).toBe("post");
      expect(config.withCredentials).toBe(true);
      expect(config.headers.get("X-CSRF-Token")).toBe("request-csrf-token");
      return response(config, 201, {
        id: "00000000-0000-0000-0000-000000000101",
        description: "Fix the kitchen tap.",
        status: "pending",
        created_at: "2025-04-03T10:00:00Z",
        updated_at: "2025-04-03T10:00:00Z",
        images: [],
        has_audio: true,
      });
    };
    apiClient.defaults.adapter = adapter;

    await createServiceRequestApiV1RequestsPost({
      description: "Fix the kitchen tap.",
      images: [image],
      audio,
    });

    const payload = capturedPayload.value;
    if (!payload) {
      throw new Error("The generated operation did not send FormData.");
    }
    expect(payload.get("description")).toBe("Fix the kitchen tap.");
    expect(payload.getAll("images")).toHaveLength(1);
    expect(payload.getAll("images")[0]).toBeInstanceOf(File);
    expect(payload.get("audio")).toBeInstanceOf(File);
  });

  it("refreshes once and retries a protected request with the rotated CSRF token", async () => {
    let protectedAttempts = 0;
    let refreshAttempts = 0;
    setCsrfToken("old-csrf-token");

    const adapter: AxiosAdapter = async (config) => {
      if (config.url === "/api/v1/auth/refresh") {
        refreshAttempts += 1;
        expect(config.headers.get("X-CSRF-Token")).toBe("old-csrf-token");
        return response(config, 200, { csrf_token: "new-csrf-token" });
      }

      protectedAttempts += 1;
      if (protectedAttempts === 1) {
        throw unauthorized(config);
      }
      expect(config.headers.get("X-CSRF-Token")).toBe("new-csrf-token");
      return response(config, 200, { ok: true });
    };
    apiClient.defaults.adapter = adapter;

    await expect(apiClient.post("/protected", {})).resolves.toMatchObject({
      data: { ok: true },
    });

    expect(refreshAttempts).toBe(1);
    expect(protectedAttempts).toBe(2);
    expect(getCsrfToken()).toBe("new-csrf-token");
  });

  it("clears CSRF state and notifies the app when refresh fails", async () => {
    setCsrfToken("old-csrf-token");
    const dispatchSpy = vi.spyOn(window, "dispatchEvent");
    const adapter: AxiosAdapter = async (config) => {
      throw unauthorized(config);
    };
    apiClient.defaults.adapter = adapter;

    await expect(apiClient.post("/protected", {})).rejects.toBeInstanceOf(
      AxiosError,
    );

    expect(getCsrfToken()).toBeNull();
    expect(
      dispatchSpy.mock.calls.some(
        ([event]) => event.type === "smartfix:session-expired",
      ),
    ).toBe(true);
  });

  it("does not automatically refresh failed authentication endpoints", async () => {
    setCsrfToken("old-csrf-token");
    let refreshAttempts = 0;
    const adapter: AxiosAdapter = async (config) => {
      if (config.url === "/api/v1/auth/refresh") {
        refreshAttempts += 1;
      }
      throw unauthorized(config);
    };
    apiClient.defaults.adapter = adapter;

    await expect(
      apiClient.post("/api/v1/auth/login", { email: "a@example.com" }),
    ).rejects.toBeInstanceOf(AxiosError);

    expect(refreshAttempts).toBe(0);
    expect(getCsrfToken()).toBe("old-csrf-token");
  });
});
