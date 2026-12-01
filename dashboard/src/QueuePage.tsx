import { Link } from "react-router";
import { api } from "./api";
import {
  DECISION_LABELS,
  STATUSES,
  STATUS_LABELS,
  date,
  money,
  sentence,
} from "./format";
import { RunPanel } from "./RunPanel";
import { Problem, StatusBadge } from "./StatusBadge";
import type { ClaimSummary } from "./types";
import { POLL_MS, useData } from "./useData";

function Outcome({ claim }: Readonly<{ claim: ClaimSummary }>) {
  if (!claim.decision) return null;
  const label = DECISION_LABELS[claim.decision];
  return claim.decision === "approve" && claim.payout !== null ? (
    <>
      {label} <span className="mono">{money(claim.payout)}</span>
    </>
  ) : (
    label
  );
}

export function QueuePage() {
  const { data: claims, failed } = useData(api.claims, POLL_MS);

  if (failed) return <Problem />;
  if (!claims) return <p className="muted">Loading the queue</p>;

  return (
    <>
      <h1>Claims queue</h1>
      <section className="counts" aria-label="Where the claims stand">
        {STATUSES.map((status) => (
          <div className={`panel filled count ${status}`} key={status}>
            <span className="label">{STATUS_LABELS[status]}</span>
            <span className="number" data-testid={`count-${status}`}>
              {claims.filter((claim) => claim.status === status).length}
            </span>
          </div>
        ))}
      </section>
      <RunPanel />
      <section className="panel">
        <table>
          <thead>
            <tr>
              <th>Claim</th>
              <th>Customer</th>
              <th>Type</th>
              <th>Summary</th>
              <th className="amount">Claimed</th>
              <th>Submitted</th>
              <th>Status</th>
              <th>Decision</th>
            </tr>
          </thead>
          <tbody>
            {claims.map((claim) => (
              <tr key={claim.claim_id}>
                <td className="mono">
                  <Link to={`/claims/${claim.claim_id}`}>{claim.claim_id}</Link>
                </td>
                <td>{claim.customer_name}</td>
                <td>{sentence(claim.claim_type)}</td>
                <td>{claim.summary}</td>
                <td className="amount">{money(claim.amount_claimed)}</td>
                <td className="mono">{date(claim.submitted_on)}</td>
                <td>
                  <StatusBadge status={claim.status} />
                </td>
                <td>
                  <Outcome claim={claim} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </>
  );
}
