import {
  csrfTokenApiV1AuthCsrfGet,
  loginApiV1AuthLoginPost,
  logoutApiV1AuthLogoutPost,
  meApiV1AuthMeGet,
  refreshApiV1AuthRefreshPost,
  resendVerificationEmailApiV1AuthVerifyEmailResendPost,
} from "../../api/generated/authentication/authentication";
import type {
  AuthUserRead,
  EmailAddressRequest,
  LoginRequest,
} from "../../api/generated/models";
import { normalizeApiError } from "../../api/client/errors";
import { setCsrfToken } from "../../api/client/csrf";

function isSessionRejection(error: unknown): boolean {
  const { status } = normalizeApiError(error);
  return status === 401 || status === 403;
}

async function refreshSession(): Promise<AuthUserRead | null> {
  const { csrf_token } = await csrfTokenApiV1AuthCsrfGet();
  setCsrfToken(csrf_token);

  const session = await refreshApiV1AuthRefreshPost();
  setCsrfToken(session.csrf_token);
  return session.user;
}

async function restoreSessionFromCookies(): Promise<AuthUserRead | null> {
  try {
    let user: AuthUserRead;

    try {
      user = await meApiV1AuthMeGet();
    } catch (error) {
      if (normalizeApiError(error).status !== 401) {
        throw error;
      }

      return await refreshSession();
    }

    try {
      const { csrf_token } = await csrfTokenApiV1AuthCsrfGet();
      setCsrfToken(csrf_token);
      return user;
    } catch (error) {
      if (normalizeApiError(error).status !== 401) {
        throw error;
      }

      return await refreshSession();
    }
  } catch (error) {
    setCsrfToken(null);
    if (isSessionRejection(error)) {
      return null;
    }
    throw error;
  }
}

let restorationInFlight: Promise<AuthUserRead | null> | null = null;

export function restoreSession(): Promise<AuthUserRead | null> {
  if (!restorationInFlight) {
    restorationInFlight = restoreSessionFromCookies().finally(() => {
      restorationInFlight = null;
    });
  }
  return restorationInFlight;
}

export async function authenticate(
  credentials: LoginRequest,
): Promise<AuthUserRead> {
  setCsrfToken(null);
  const session = await loginApiV1AuthLoginPost(credentials);
  setCsrfToken(session.csrf_token);
  return session.user;
}

export function resendVerificationEmail(
  request: EmailAddressRequest,
): Promise<void> {
  return resendVerificationEmailApiV1AuthVerifyEmailResendPost(request).then(
    () => undefined,
  );
}

export async function endSession(): Promise<void> {
  try {
    await logoutApiV1AuthLogoutPost();
    setCsrfToken(null);
  } catch (error) {
    if (isSessionRejection(error)) {
      setCsrfToken(null);
    }
    throw error;
  }
}
