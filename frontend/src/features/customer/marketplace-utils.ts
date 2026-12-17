import { normalizeApiError } from "../../api/client/errors";

export function getMarketplaceErrorMessage(error: unknown): string {
  const { status } = normalizeApiError(error);

  if (status === 401) {
    return "Your session may have expired. Sign in again to continue.";
  }
  if (status === 403) {
    return "You don’t have permission to access this marketplace information.";
  }
  if (status === 404) {
    return "This professional or address is no longer available.";
  }
  if (status === 409) {
    return "This change conflicts with the current information. Refresh and try again.";
  }
  if (status === 422) {
    return "Check the information you entered and try again.";
  }
  if (status === 503 || status === undefined) {
    return "SmartFix is temporarily unavailable. Please try again shortly.";
  }
  return "We couldn’t complete that marketplace action. Please try again.";
}

export function formatPrice(priceMinor: number, currency: string): string {
  return new Intl.NumberFormat(undefined, {
    style: "currency",
    currency,
    minimumFractionDigits: 0,
    maximumFractionDigits: 2,
  }).format(priceMinor / 100);
}

export const customerProfileQueryKey = ["customer", "profile"] as const;
export const customerAddressesQueryKey = ["customer", "addresses"] as const;
export const marketplaceCategoriesQueryKey = ["marketplace", "categories"] as const;
