import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRef, useState, type FormEvent } from "react";

import {
  getMyVerificationStatusApiV1WorkersMeVerificationGet,
  submitMyVerificationApiV1WorkersMeVerificationPost,
} from "../../../api/generated/professional-verification/professional-verification";
import ErrorState from "../../../components/common/ErrorState";
import LoadingState from "../../../components/common/LoadingState";
import { getWorkerErrorMessage } from "../worker-utils";

const verificationQueryKey = ["worker", "verification"];

const statusLabels = {
  not_submitted: "Not submitted",
  pending: "Under review",
  verified: "Verified",
  rejected: "Rejected",
} as const;

export default function WorkerVerificationPanel() {
  const queryClient = useQueryClient();
  const identityInput = useRef<HTMLInputElement>(null);
  const businessInput = useRef<HTMLInputElement>(null);
  const [identityDocument, setIdentityDocument] = useState<File | null>(null);
  const [businessDocument, setBusinessDocument] = useState<File | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);

  const statusQuery = useQuery({
    queryKey: verificationQueryKey,
    queryFn: () => getMyVerificationStatusApiV1WorkersMeVerificationGet(),
  });
  const submitVerification = useMutation({
    mutationFn: () => {
      if (!identityDocument) {
        throw new Error("Choose an identity document before submitting.");
      }
      const documents = [identityDocument];
      const document_types: ("identity" | "business_registration")[] = [
        "identity",
      ];
      if (statusQuery.data?.provider_type === "shop") {
        if (!businessDocument) {
          throw new Error(
            "Choose a business registration document before submitting.",
          );
        }
        documents.push(businessDocument);
        document_types.push("business_registration");
      }
      return submitMyVerificationApiV1WorkersMeVerificationPost({
        document_types,
        documents,
      });
    },
    onSuccess: async () => {
      setIdentityDocument(null);
      setBusinessDocument(null);
      if (identityInput.current) {
        identityInput.current.value = "";
      }
      if (businessInput.current) {
        businessInput.current.value = "";
      }
      setSuccessMessage("Your verification documents were submitted securely.");
      await queryClient.invalidateQueries({ queryKey: verificationQueryKey });
    },
    onError: (error) => {
      setErrorMessage(getWorkerErrorMessage(error, "verification"));
    },
  });

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setErrorMessage(null);
    setSuccessMessage(null);
    if (!identityDocument) {
      setErrorMessage("Choose an identity document before submitting.");
      return;
    }
    if (
      statusQuery.data?.provider_type === "shop" &&
      !businessDocument
    ) {
      setErrorMessage(
        "Choose a business registration document before submitting.",
      );
      return;
    }
    submitVerification.mutate();
  }

  return (
    <section
      aria-labelledby="worker-verification-heading"
      className="rounded-2xl border border-gray-200 bg-white p-5 shadow-sm sm:p-7"
    >
      <p className="text-sm font-semibold text-green-800">Account trust</p>
      <h2
        className="mt-1 text-xl font-bold tracking-tight text-gray-950"
        id="worker-verification-heading"
      >
        Professional verification
      </h2>
      <p className="mt-2 text-sm leading-6 text-gray-600">
        Verification documents are private and reviewed by an authorized
        administrator. Submitting documents does not automatically verify your
        profile.
      </p>

      {statusQuery.isPending ? (
        <div className="mt-4">
          <LoadingState label="Loading verification status" />
        </div>
      ) : statusQuery.isError ? (
        <div className="mt-4 space-y-3">
          <ErrorState
            title="Verification status unavailable"
            message={getWorkerErrorMessage(statusQuery.error, "load")}
          />
          <button
            className="rounded-lg border border-gray-300 px-3 py-2 text-sm font-semibold text-gray-800"
            onClick={() => void statusQuery.refetch()}
            type="button"
          >
            Retry
          </button>
        </div>
      ) : (
        <>
          <div className="mt-4 flex flex-wrap items-center gap-3">
            <span className="text-sm font-semibold text-gray-900">
              Status: {statusLabels[statusQuery.data.status]}
            </span>
            {statusQuery.data.document_count > 0 && (
              <span className="text-sm text-gray-600">
                {statusQuery.data.document_count} current-submission{" "}
                {statusQuery.data.document_count === 1 ? "document" : "documents"}
              </span>
            )}
          </div>
          {statusQuery.data.review_note && (
            <p className="mt-3 rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-950">
              Reviewer note: {statusQuery.data.review_note}
            </p>
          )}

          {(statusQuery.data.status === "not_submitted" ||
            statusQuery.data.status === "rejected") && (
            <form className="mt-5 space-y-4" onSubmit={handleSubmit}>
              <div>
                <label
                  className="mb-1.5 block text-sm font-medium text-gray-900"
                  htmlFor="verification-identity-document"
                >
                  Identity document
                </label>
                <input
                  accept=".pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png"
                  className="block w-full text-sm text-gray-700 file:mr-3 file:rounded-lg file:border-0 file:bg-gray-100 file:px-3 file:py-2 file:text-sm file:font-semibold file:text-gray-800"
                  id="verification-identity-document"
                  onChange={(event) => {
                    setIdentityDocument(event.currentTarget.files?.[0] ?? null);
                    setErrorMessage(null);
                  }}
                  ref={identityInput}
                  required
                  type="file"
                />
              </div>
              {statusQuery.data.provider_type === "shop" && (
                <div>
                  <label
                    className="mb-1.5 block text-sm font-medium text-gray-900"
                    htmlFor="verification-business-document"
                  >
                    Business registration document
                  </label>
                  <input
                    accept=".pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png"
                    className="block w-full text-sm text-gray-700 file:mr-3 file:rounded-lg file:border-0 file:bg-gray-100 file:px-3 file:py-2 file:text-sm file:font-semibold file:text-gray-800"
                    id="verification-business-document"
                    onChange={(event) => {
                      setBusinessDocument(
                        event.currentTarget.files?.[0] ?? null,
                      );
                      setErrorMessage(null);
                    }}
                    ref={businessInput}
                    required
                    type="file"
                  />
                </div>
              )}
              <p className="text-xs leading-5 text-gray-500">
                PDF, JPEG, or PNG files are accepted. Keep original documents
                accessible in case an administrator requests a clearer copy.
              </p>
              {errorMessage && (
                <p className="text-sm text-red-700" role="alert">
                  {errorMessage}
                </p>
              )}
              <button
                className="rounded-xl bg-gray-950 px-4 py-2.5 text-sm font-semibold text-white hover:bg-gray-800 disabled:cursor-wait disabled:opacity-60"
                disabled={submitVerification.isPending}
                type="submit"
              >
                {submitVerification.isPending
                  ? "Submitting…"
                  : statusQuery.data.status === "rejected"
                    ? "Resubmit documents"
                    : "Submit for verification"}
              </button>
            </form>
          )}
          {successMessage && (
            <p
              className="mt-4 rounded-xl border border-green-200 bg-green-50 p-3 text-sm text-green-900"
              role="status"
            >
              {successMessage}
            </p>
          )}
          {submitVerification.isError && !errorMessage && (
            <p className="mt-4 text-sm text-red-700" role="alert">
              {getWorkerErrorMessage(submitVerification.error, "verification")}
            </p>
          )}
        </>
      )}
    </section>
  );
}
