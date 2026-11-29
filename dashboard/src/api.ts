import type { Claim, ClaimSummary, Policy, PreviousClaim } from "./types";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, init);
  if (!response.ok) {
    const { detail } = (await response.json()) as { detail: string };
    throw new Error(detail);
  }
  return (await response.json()) as T;
}

export const api = {
  claims: () => request<ClaimSummary[]>("/api/claims"),
  claim: (claimId: string) => request<Claim>(`/api/claims/${claimId}`),
  policy: (policyId: string) => request<Policy>(`/api/policies/${policyId}`),
  history: (customerId: string) =>
    request<PreviousClaim[]>(`/api/customers/${customerId}/claims`),
};
