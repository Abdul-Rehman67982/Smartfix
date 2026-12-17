import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";

import { useAuth } from "../../auth/AuthProvider";
import {
  getMyCustomerProfileApiV1CustomersMeGet,
} from "../../../api/generated/customers/customers";
import {
  formatDate,
} from "../customer-utils";
import CustomerRequestsPanel from "../components/CustomerRequestsPanel";
import ServiceRequestForm from "../components/ServiceRequestForm";
import type { ServiceRequestRead } from "../../../api/generated/models";
import ErrorState from "../../../components/common/ErrorState";
import { getMarketplaceErrorMessage, customerProfileQueryKey } from "../marketplace-utils";

export default function CustomerDashboardPage() {
  const { user } = useAuth();
  const [newlyCreatedRequestId, setNewlyCreatedRequestId] = useState<
    string | null
  >(null);
  const [rebookDescription, setRebookDescription] = useState<string | null>(
    null,
  );
  const profileQuery = useQuery({
    queryKey: customerProfileQueryKey,
    queryFn: getMyCustomerProfileApiV1CustomersMeGet,
  });

  function handleCreated(request: ServiceRequestRead) {
    setNewlyCreatedRequestId(request.id);
    setRebookDescription(null);
  }

  return (
    <div className="space-y-8">
      <header className="rounded-3xl bg-gray-950 px-6 py-8 text-white sm:px-9 sm:py-10">
        <p className="text-sm font-semibold text-green-300">
          Customer workspace
        </p>
        <h1 className="mt-2 text-3xl font-bold tracking-tight sm:text-4xl">
          Welcome back
        </h1>
        <p className="mt-3 max-w-2xl break-all text-sm leading-6 text-gray-300 sm:text-base">
          {user?.email ??
            "Manage your home-service requests from one place."}
        </p>
        <Link
          className="mt-5 inline-flex rounded-xl bg-green-500 px-4 py-2.5 text-sm font-bold text-gray-950 hover:bg-green-400"
          to="/customer/marketplace"
        >
          Discover professionals
        </Link>
      </header>

      <div className="grid gap-6 lg:grid-cols-[minmax(0,1.5fr)_minmax(18rem,0.8fr)]">
        <ServiceRequestForm
          initialDescription={rebookDescription ?? undefined}
          onCreated={handleCreated}
        />

        <section
          aria-labelledby="account-profile-heading"
          className="rounded-2xl border border-gray-200 bg-white p-5 shadow-sm sm:p-7"
        >
          <p className="text-sm font-semibold text-green-800">Your account</p>
          <h2
            className="mt-1 text-xl font-bold tracking-tight text-gray-950"
            id="account-profile-heading"
          >
            Profile summary
          </h2>
          {profileQuery.isPending ? (
            <div className="mt-5">
              <p className="text-sm text-gray-600">Loading your profile…</p>
            </div>
          ) : profileQuery.isError ? (
            <div className="mt-5">
              <ErrorState
                title="Profile summary unavailable"
                message={getMarketplaceErrorMessage(profileQuery.error)}
              />
            </div>
          ) : (
          <dl className="mt-5 space-y-4">
            <div>
              <dt className="text-xs font-medium uppercase tracking-wide text-gray-500">
                Email
              </dt>
              <dd className="mt-1 break-all text-sm font-medium text-gray-900">
                {profileQuery.data.email}
              </dd>
            </div>
            <div>
              <dt className="text-xs font-medium uppercase tracking-wide text-gray-500">
                Name
              </dt>
              <dd className="mt-1 text-sm font-medium text-gray-900">
                {profileQuery.data.full_name}
              </dd>
            </div>
            <div>
              <dt className="text-xs font-medium uppercase tracking-wide text-gray-500">
                Phone
              </dt>
              <dd className="mt-1 text-sm font-medium text-gray-900">
                {profileQuery.data.phone_number}
              </dd>
            </div>
            {profileQuery.data.created_at && (
              <div>
                <dt className="text-xs font-medium uppercase tracking-wide text-gray-500">
                  Account created
                </dt>
                <dd className="mt-1 text-sm font-medium text-gray-900">
                  {formatDate(profileQuery.data.created_at)}
                </dd>
              </div>
            )}
          </dl>
          )}
          <div className="mt-6 flex flex-wrap gap-3">
            <Link
              className="rounded-xl border border-gray-300 px-4 py-2.5 text-sm font-semibold text-gray-800 hover:bg-gray-50"
              to="/customer/profile"
            >
              Manage profile and addresses
            </Link>
            <Link
              className="rounded-xl border border-gray-300 px-4 py-2.5 text-sm font-semibold text-gray-800 hover:bg-gray-50"
              to="/customer/marketplace"
            >
              Browse professionals
            </Link>
          </div>
        </section>
      </div>

      <CustomerRequestsPanel
        newlyCreatedRequestId={newlyCreatedRequestId}
        onRebook={(description) => setRebookDescription(description)}
      />
    </div>
  );
}
