import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";

import {
  confirmEmailChangeApiV1AuthConfirmEmailChangePost,
  verifyEmailApiV1AuthVerifyEmailPost,
} from "../../../api/generated/authentication/authentication";
import { AUTH_SESSION_EXPIRED_EVENT } from "../../../api/client/axios-instance";

export default function VerifyEmailPage() {
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const attempted = useRef(false);
  const token = searchParams.get("token");
  const isEmailChange = searchParams.get("purpose") === "email_change";
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!token) {
      setError("This verification link is missing its token.");
      return;
    }
    if (attempted.current) {
      return;
    }
    attempted.current = true;

    const verify = isEmailChange
      ? confirmEmailChangeApiV1AuthConfirmEmailChangePost({ token })
      : verifyEmailApiV1AuthVerifyEmailPost({ token });

    void verify
      .then(() => {
        if (isEmailChange) {
          window.dispatchEvent(new Event(AUTH_SESSION_EXPIRED_EVENT));
        }
        navigate("/login", {
          replace: true,
          state: isEmailChange ? { emailChanged: true } : { emailVerified: true },
        });
      })
      .catch(() => {
        setError(
          "This verification link is invalid or expired. Sign in and request a new verification email.",
        );
      });
  }, [isEmailChange, navigate, token]);

  return (
    <section className="mx-auto max-w-md rounded-2xl border border-gray-200 p-6">
      <h1 className="text-2xl font-bold tracking-tight">
        {isEmailChange ? "Confirming your email change" : "Verifying your email"}
      </h1>
      {error ? (
        <>
          <p className="mt-3 text-sm text-red-700" role="alert">
            {error}
          </p>
          <Link
            className="mt-5 inline-flex rounded-xl bg-gray-950 px-4 py-2.5 text-sm font-semibold text-white hover:bg-gray-800"
            to="/login"
          >
            Go to sign in
          </Link>
        </>
      ) : (
        <p className="mt-3 text-sm text-gray-600" role="status">
          Please wait while we verify your email. You’ll be redirected to sign in.
        </p>
      )}
    </section>
  );
}
