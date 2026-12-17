import { normalizeApiError } from "../../api/client/errors";

export type AuthErrorContext =
  | "login"
  | "registration"
  | "verification"
  | "logout"
  | "session";

export function getAuthErrorMessage(
  error: unknown,
  context: AuthErrorContext,
): string {
  const { code, status } = normalizeApiError(error);

  if (status === 401 && context === "login") {
    return "The email or password is incorrect.";
  }
  if (code === "email_not_verified") {
    return "Verify your email address before signing in.";
  }
  if (status === 409 && context === "registration") {
    return "An account with this email already exists.";
  }
  if (status === 422) {
    return "Please check the information you entered.";
  }
  if (status === 429 && context === "login") {
    return "Too many sign-in attempts. Please wait before trying again.";
  }
  if (status === 429 && context === "verification") {
    return "Please wait a minute before requesting another verification email.";
  }
  if (status === 503) {
    return "Authentication is temporarily unavailable. Please try again shortly.";
  }
  if (status === undefined) {
    return "We couldn't connect to SmartFix. Check your connection and try again.";
  }

  switch (context) {
    case "login":
      return "We couldn't sign you in. Please try again.";
    case "registration":
      return "We couldn't create your account. Please try again.";
    case "verification":
      return "We couldn't resend the verification email. Please try again.";
    case "logout":
      return "We couldn't sign you out. Please try again.";
    case "session":
      return "We couldn't restore your session. Please try again.";
  }
}
