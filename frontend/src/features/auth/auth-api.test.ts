import { beforeEach, describe, expect, it, vi } from "vitest";

import {
  csrfTokenApiV1AuthCsrfGet,
  loginApiV1AuthLoginPost,
  logoutApiV1AuthLogoutPost,
  meApiV1AuthMeGet,
  refreshApiV1AuthRefreshPost,
} from "../../api/generated/authentication/authentication";
import type { AuthSessionResponse, AuthUserRead } from "../../api/generated/models";
import { getCsrfToken, setCsrfToken } from "../../api/client/csrf";
import { authenticate, endSession, restoreSession } from "./auth-api";

vi.mock("../../api/generated/authentication/authentication", () => ({
  csrfTokenApiV1AuthCsrfGet: vi.fn(),
  loginApiV1AuthLoginPost: vi.fn(),
  logoutApiV1AuthLogoutPost: vi.fn(),
  meApiV1AuthMeGet: vi.fn(),
  refreshApiV1AuthRefreshPost: vi.fn(),
}));

const user: AuthUserRead = {
  id: "00000000-0000-0000-0000-000000000001",
  email: "worker@example.com",
  role: "worker",
  is_active: true,
  is_verified: true,
  created_at: "2025-01-01T00:00:00Z",
};

const session: AuthSessionResponse = {
  csrf_token: "rotated-csrf-token",
  expires_in: 900,
  user,
};

function unauthorizedError() {
  return Object.assign(new Error("Unauthorized"), {
    isAxiosError: true,
    response: { status: 401, data: { error: { message: "private detail" } } },
  });
}

describe("authentication API utilities", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    setCsrfToken(null);
  });

  it("restores a valid access session and loads its CSRF token", async () => {
    vi.mocked(meApiV1AuthMeGet).mockResolvedValue(user);
    vi.mocked(csrfTokenApiV1AuthCsrfGet).mockResolvedValue({
      csrf_token: "restored-csrf-token",
    });

    await expect(restoreSession()).resolves.toEqual(user);

    expect(csrfTokenApiV1AuthCsrfGet).toHaveBeenCalledOnce();
    expect(refreshApiV1AuthRefreshPost).not.toHaveBeenCalled();
    expect(getCsrfToken()).toBe("restored-csrf-token");
  });

  it("refreshes an expired access session using the refresh-cookie CSRF token", async () => {
    vi.mocked(meApiV1AuthMeGet).mockRejectedValue(unauthorizedError());
    vi.mocked(csrfTokenApiV1AuthCsrfGet).mockResolvedValue({
      csrf_token: "refresh-csrf-token",
    });
    vi.mocked(refreshApiV1AuthRefreshPost).mockImplementation(async () => {
      expect(getCsrfToken()).toBe("refresh-csrf-token");
      return session;
    });

    await expect(restoreSession()).resolves.toEqual(user);

    expect(refreshApiV1AuthRefreshPost).toHaveBeenCalledOnce();
    expect(getCsrfToken()).toBe("rotated-csrf-token");
  });

  it("clears the in-memory CSRF token when refresh is rejected", async () => {
    vi.mocked(meApiV1AuthMeGet).mockRejectedValue(unauthorizedError());
    vi.mocked(csrfTokenApiV1AuthCsrfGet).mockResolvedValue({
      csrf_token: "refresh-csrf-token",
    });
    vi.mocked(refreshApiV1AuthRefreshPost).mockRejectedValue(
      unauthorizedError(),
    );

    await expect(restoreSession()).resolves.toBeNull();
    expect(getCsrfToken()).toBeNull();
  });

  it("sends only login credentials and retains the returned CSRF token", async () => {
    vi.mocked(loginApiV1AuthLoginPost).mockResolvedValue(session);

    await expect(
      authenticate({ email: "worker@example.com", password: "example-pass" }),
    ).resolves.toEqual(user);

    expect(loginApiV1AuthLoginPost).toHaveBeenCalledWith({
      email: "worker@example.com",
      password: "example-pass",
    });
    expect(getCsrfToken()).toBe("rotated-csrf-token");
  });

  it("clears CSRF memory after a successful logout", async () => {
    setCsrfToken("current-csrf-token");
    vi.mocked(logoutApiV1AuthLogoutPost).mockResolvedValue({
      message: "Logged out.",
    });

    await endSession();

    expect(logoutApiV1AuthLogoutPost).toHaveBeenCalledOnce();
    expect(getCsrfToken()).toBeNull();
  });
});
