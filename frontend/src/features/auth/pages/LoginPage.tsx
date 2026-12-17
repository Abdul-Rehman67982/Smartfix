import { useRef, useState, type FormEvent } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";

import { normalizeApiError } from "../../../api/client/errors";
import { getAuthErrorMessage } from "../auth-errors";
import { homePathForRole } from "../route-guards";
import { useAuth } from "../AuthProvider";
import { resendVerificationEmail } from "../auth-api";

export default function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const submitting = useRef(false);
  const routeState = location.state;
  const registrationComplete =
    typeof routeState === "object" &&
    routeState !== null &&
    "registrationComplete" in routeState &&
    routeState.registrationComplete === true;
  const verificationEmailFromRoute =
    typeof routeState === "object" &&
    routeState !== null &&
    "verificationEmail" in routeState &&
    typeof routeState.verificationEmail === "string"
      ? routeState.verificationEmail
      : "";
  const emailVerified =
    typeof routeState === "object" &&
    routeState !== null &&
    "emailVerified" in routeState &&
    routeState.emailVerified === true;
  const emailChanged =
    typeof routeState === "object" &&
    routeState !== null &&
    "emailChanged" in routeState &&
    routeState.emailChanged === true;
  const verificationDeliveryFailed =
    typeof routeState === "object" &&
    routeState !== null &&
    "verificationDeliveryFailed" in routeState &&
    routeState.verificationDeliveryFailed === true;
  const [email, setEmail] = useState(verificationEmailFromRoute);
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [showVerificationDialog, setShowVerificationDialog] =
    useState(registrationComplete);
  const [verificationEmail, setVerificationEmail] = useState(
    verificationEmailFromRoute,
  );
  const [canResendVerification, setCanResendVerification] = useState(false);
  const [isResending, setIsResending] = useState(false);
  const [resendMessage, setResendMessage] = useState<string | null>(null);
  const [resendError, setResendError] = useState<string | null>(null);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitting.current) {
      return;
    }

    submitting.current = true;
    setIsSubmitting(true);
    setError(null);
    try {
      const user = await login({ email: email.trim(), password });
      navigate(homePathForRole(user.role), { replace: true });
    } catch (submitError) {
      setError(getAuthErrorMessage(submitError, "login"));
      setCanResendVerification(
        normalizeApiError(submitError).code === "email_not_verified",
      );
      setVerificationEmail(email.trim());
    } finally {
      submitting.current = false;
      setIsSubmitting(false);
    }
  }

  async function handleResendVerification() {
    const targetEmail = (verificationEmail || email).trim();
    if (!targetEmail || isResending) {
      return;
    }

    setIsResending(true);
    setResendMessage(null);
    setResendError(null);
    try {
      await resendVerificationEmail({ email: targetEmail });
      setResendMessage(
        "If this account needs verification, a new link will be sent. Check your inbox and spam folder.",
      );
    } catch (resendRequestError) {
      setResendError(getAuthErrorMessage(resendRequestError, "verification"));
    } finally {
      setIsResending(false);
    }
  }

  return (
    <section className="mx-auto max-w-md">
      <h1 className="text-3xl font-bold tracking-tight">Log in</h1>
      <p className="mt-2 text-sm text-gray-600">
        Sign in to continue to your SmartFix workspace.
      </p>
      {emailVerified && (
        <p
          className="mt-5 rounded-xl border border-green-200 bg-green-50 p-3 text-sm text-green-900"
          role="status"
        >
          Your email is verified. You can now sign in.
        </p>
      )}
      {emailChanged && (
        <p
          className="mt-5 rounded-xl border border-green-200 bg-green-50 p-3 text-sm text-green-900"
          role="status"
        >
          Your email was updated. Sign in with your new email address.
        </p>
      )}
      <form
        aria-label="Log in"
        className="mt-8 space-y-5"
        onSubmit={(event) => void handleSubmit(event)}
      >
        <div>
          <label className="mb-2 block text-sm font-medium" htmlFor="login-email">
            Email
          </label>
          <input
            autoComplete="email"
            className="w-full rounded-xl border border-gray-300 px-3 py-2.5 focus:border-green-700 focus:outline-none focus:ring-2 focus:ring-green-700/20"
            id="login-email"
            maxLength={320}
            name="email"
            onChange={(event) => setEmail(event.currentTarget.value)}
            required
            type="email"
            value={email}
          />
        </div>
        <div>
          <label
            className="mb-2 block text-sm font-medium"
            htmlFor="login-password"
          >
            Password
          </label>
          <input
            autoComplete="current-password"
            className="w-full rounded-xl border border-gray-300 px-3 py-2.5 focus:border-green-700 focus:outline-none focus:ring-2 focus:ring-green-700/20"
            id="login-password"
            maxLength={128}
            name="password"
            onChange={(event) => setPassword(event.currentTarget.value)}
            required
            type="password"
            value={password}
          />
        </div>
        {error && (
          <p className="text-sm text-red-700" role="alert">
            {error}
          </p>
        )}
        {canResendVerification && (
          <div className="space-y-2">
            <button
              className="text-sm font-semibold text-green-800 underline disabled:cursor-wait disabled:opacity-60"
              disabled={isResending}
              onClick={() => void handleResendVerification()}
              type="button"
            >
              {isResending ? "Sending…" : "Resend verification email"}
            </button>
            {resendMessage && (
              <p className="text-sm text-green-800" role="status">
                {resendMessage}
              </p>
            )}
            {resendError && (
              <p className="text-sm text-red-700" role="alert">
                {resendError}
              </p>
            )}
          </div>
        )}
        <button
          className="w-full rounded-xl bg-gray-950 px-4 py-3 text-sm font-semibold text-white hover:bg-gray-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-green-700 disabled:cursor-wait disabled:opacity-60"
          disabled={isSubmitting}
          type="submit"
        >
          {isSubmitting ? "Signing in…" : "Sign in"}
        </button>
      </form>
      <p className="mt-6 text-sm text-gray-600">
        New to SmartFix?{" "}
        <Link className="font-semibold text-green-800 underline" to="/register">
          Create an account
        </Link>
      </p>
      {showVerificationDialog && registrationComplete && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-gray-950/50 p-4">
          <div
            aria-labelledby="verify-email-title"
            aria-modal="true"
            className="w-full max-w-md rounded-2xl bg-white p-6 shadow-2xl"
            role="dialog"
          >
            <h2
              className="text-xl font-bold tracking-tight"
              id="verify-email-title"
            >
              Verify your email
            </h2>
            <p className="mt-3 text-sm leading-6 text-gray-700">
              {verificationDeliveryFailed
                ? "Your account was created, but SmartFix could not send the verification email. Check your SMTP setup and use Resend email to try again."
                : "Email verification is required to finish registration. A verification link was sent to"}
              {!verificationDeliveryFailed && (
                <>
                  {" "}
                  <span className="font-semibold">{verificationEmail}</span>.
                  Open the link to verify your account. Check your spam or junk
                  folder if it does not arrive shortly.
                </>
              )}
            </p>
            {resendMessage && (
              <p className="mt-3 text-sm text-green-800" role="status">
                {resendMessage}
              </p>
            )}
            {resendError && (
              <p className="mt-3 text-sm text-red-700" role="alert">
                {resendError}
              </p>
            )}
            <div className="mt-6 flex flex-col gap-3 sm:flex-row sm:justify-end">
              <button
                className="rounded-xl border border-gray-300 px-4 py-2.5 text-sm font-semibold text-gray-800 hover:bg-gray-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-green-700 disabled:cursor-wait disabled:opacity-60"
                disabled={isResending}
                onClick={() => void handleResendVerification()}
                type="button"
              >
                {isResending ? "Sending…" : "Resend email"}
              </button>
              <button
                className="rounded-xl bg-gray-950 px-4 py-2.5 text-sm font-semibold text-white hover:bg-gray-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-green-700"
                onClick={() => setShowVerificationDialog(false)}
                type="button"
              >
                Continue to sign in
              </button>
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
