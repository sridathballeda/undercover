import type {
  Claim,
  ClaimSummary,
  DocumentContents,
  Handler,
  Instructions,
  Policy,
  PreviousClaim,
  Run,
  Step,
} from "./types";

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
  steps: (claimId: string) => request<Step[]>(`/api/claims/${claimId}/steps`),
  policy: (policyId: string) => request<Policy>(`/api/policies/${policyId}`),
  history: (customerId: string) =>
    request<PreviousClaim[]>(`/api/customers/${customerId}/claims`),
  handlers: () => request<Handler[]>("/api/handlers"),
  latestRun: () => request<Run | null>("/api/runs/latest"),
  instructions: () => request<Instructions>("/api/instructions"),
  documents: () => request<DocumentContents[]>("/api/documents"),
  signOff: (claimId: string, handlerId: string) =>
    request<Claim>(`/api/claims/${claimId}/sign-off`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ handler_id: handlerId }),
    }),
};
