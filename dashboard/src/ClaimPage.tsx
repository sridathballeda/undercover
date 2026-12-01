import { useCallback } from "react";
import { Link, useParams } from "react-router";
import { AgentActivity } from "./AgentActivity";
import { api } from "./api";
import {
  DECISION_LABELS,
  addOn,
  date,
  dateTime,
  money,
  sentence,
} from "./format";
import { SignOffPanel } from "./SignOffPanel";
import { Problem, StatusBadge } from "./StatusBadge";
import type { Claim, PlanLimits } from "./types";
import { POLL_MS, useData } from "./useData";

const LIMITS: [keyof PlanLimits, string][] = [
  ["trip_cancellation_max", "Trip cancellation and interruption"],
  ["trip_delay_max", "Trip delay"],
  ["baggage_delay_max", "Baggage delay"],
  ["baggage_max", "Baggage and personal effects"],
  ["per_item_limit", "Per item"],
  ["passport_max", "Passport and travel documents"],
  ["emergency_medical_max", "Emergency medical"],
  ["deductible", "Deductible"],
];

function Story({ claim }: Readonly<{ claim: Claim }>) {
  return (
    <section className="panel">
      <h2>The customer's story</h2>
      <p className="story">{claim.story}</p>
      <p className="muted">
        {claim.incident_location},{" "}
        <span className="mono">{date(claim.incident_date)}</span>
      </p>
    </section>
  );
}

function Items({ claim }: Readonly<{ claim: Claim }>) {
  return (
    <section className="panel">
      <h2>Items claimed</h2>
      <table>
        <thead>
          <tr>
            <th>Item</th>
            <th>Category</th>
            <th className="amount">Amount</th>
          </tr>
        </thead>
        <tbody>
          {claim.items.map((item) => (
            <tr key={item.description}>
              <td>{item.description}</td>
              <td>{sentence(item.category)}</td>
              <td className="amount">{money(item.amount)}</td>
            </tr>
          ))}
        </tbody>
        <tfoot>
          <tr>
            <td colSpan={2}>Total claimed</td>
            <td className="amount">{money(claim.amount_claimed)}</td>
          </tr>
        </tfoot>
      </table>
    </section>
  );
}

function Documents({ claim }: Readonly<{ claim: Claim }>) {
  return (
    <section className="panel">
      <h2>Documents</h2>
      {claim.documents.map((document) => (
        <article className="document" key={document.name}>
          <h3>
            {document.name}{" "}
            <span className="muted">({sentence(document.type)})</span>
          </h3>
          <p>{document.content}</p>
        </article>
      ))}
    </section>
  );
}

function Payout({ claim }: Readonly<{ claim: Claim }>) {
  if (claim.payment)
    return (
      <p>
        Paid <span className="mono">{money(claim.payment.amount)}</span> on{" "}
        <span className="mono">{dateTime(claim.payment.paid_at)}</span>.
      </p>
    );
  if (claim.status === "waiting_for_sign_off")
    return (
      <p>The payout is over the limit and waits for a handler's sign-off.</p>
    );
  return <p>Not paid yet.</p>;
}

/** The decision's color, or Raspberry for a claim left for a handler. */
function tone(claim: Claim): string {
  if (claim.decision) return ` filled ${claim.decision.decision}`;
  return claim.status === "left_for_handler" ? " filled left_for_handler" : "";
}

function DecisionPanel({ claim }: Readonly<{ claim: Claim }>) {
  const { decision, sign_off: signOff } = claim;
  return (
    <section className={`panel decision${tone(claim)}`}>
      <h2>The agent's decision</h2>
      {decision ? (
        <>
          <p className="verdict">
            {DECISION_LABELS[decision.decision]}
            {decision.decision === "approve" && (
              <span className="mono">{money(decision.payout)}</span>
            )}
          </p>
          <p className="reason">{decision.reason}</p>
          <dl className="facts">
            <dt>Policy section</dt>
            <dd>{decision.policy_section}</dd>
            <dt>Decided</dt>
            <dd className="mono">{dateTime(decision.decided_at)}</dd>
            {signOff && (
              <>
                <dt>Signed off by</dt>
                <dd>
                  {signOff.handler_name},{" "}
                  <span className="mono">
                    {dateTime(signOff.signed_off_at)}
                  </span>
                </dd>
              </>
            )}
          </dl>
          {decision.decision === "approve" && <Payout claim={claim} />}
        </>
      ) : (
        <p className="muted">
          {claim.status === "left_for_handler"
            ? "The agent couldn't decide this claim after two tries, so it's left for a handler."
            : "The agent hasn't decided this claim yet."}
        </p>
      )}
    </section>
  );
}

function PolicyPanel({ policyId }: Readonly<{ policyId: string }>) {
  const load = useCallback(() => api.policy(policyId), [policyId]);
  const { data: policy } = useData(load);
  if (!policy) return null;
  const limits = policy.plan_limits;
  return (
    <section className="panel">
      <h2>The policy</h2>
      <dl className="facts">
        <dt>Policy</dt>
        <dd className="mono">{policy.policy_id}</dd>
        <dt>Plan</dt>
        <dd>{limits.name}</dd>
        <dt>Add-ons</dt>
        <dd>
          {policy.add_ons.length
            ? policy.add_ons.map(addOn).join(", ")
            : "None"}
        </dd>
        <dt>Bought</dt>
        <dd>
          <span className="mono">{date(policy.purchased_on)}</span>, through{" "}
          {policy.sold_through}
        </dd>
        <dt>Trip</dt>
        <dd>
          {policy.trip.destination},{" "}
          <span className="mono">
            {date(policy.trip.departs_on)} to {date(policy.trip.returns_on)}
          </span>
        </dd>
        <dt>Trip cost</dt>
        <dd className="mono">{money(policy.trip.trip_cost)}</dd>
        <dt>Travelers</dt>
        <dd>{policy.travelers.join(", ")}</dd>
        <dt>Waiting periods</dt>
        <dd>
          Trip delay{" "}
          <span className="mono">{limits.trip_delay_waiting_hours}</span> hours,
          baggage delay{" "}
          <span className="mono">{limits.baggage_delay_waiting_hours}</span>{" "}
          hours
        </dd>
      </dl>
      <table aria-label="Plan limits">
        <thead>
          <tr>
            <th>Limit</th>
            <th className="amount">Amount</th>
          </tr>
        </thead>
        <tbody>
          {LIMITS.map(([key, label]) => (
            <tr key={key}>
              <td>{label}</td>
              <td className="amount">{money(Number(limits[key]))}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

function History({ customerId }: Readonly<{ customerId: string }>) {
  const load = useCallback(() => api.history(customerId), [customerId]);
  const { data: history } = useData(load);
  if (!history) return null;
  return (
    <section className="panel">
      <h2>Claim history</h2>
      {history.length ? (
        <table>
          <tbody>
            {history.map((claim) => (
              <tr key={claim.claim_id}>
                <td className="mono">{date(claim.filed_on)}</td>
                <td>{claim.summary}</td>
                <td>{sentence(claim.outcome)}</td>
                <td className="amount">{money(claim.amount_paid)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : (
        <p className="muted">No earlier claims.</p>
      )}
    </section>
  );
}

export function ClaimPage() {
  const { claimId = "" } = useParams();
  const load = useCallback(() => api.claim(claimId), [claimId]);
  const { data: claim, failed, setData } = useData(load, POLL_MS);

  if (failed) return <Problem />;
  if (!claim) return <p className="muted">Loading the claim</p>;

  return (
    <>
      <header className="claim-head">
        <Link to="/">Back to the queue</Link>
        <div className="id-line">
          <span className="mono">{claim.claim_id}</span>
          <StatusBadge status={claim.status} />
        </div>
        <h1>{claim.summary}</h1>
        <p className="muted">
          {claim.customer_name}, {sentence(claim.claim_type)}, claimed{" "}
          <span className="mono">{money(claim.amount_claimed)}</span>, submitted{" "}
          <span className="mono">{date(claim.submitted_on)}</span>
        </p>
      </header>
      <div className="claim-grid">
        <div className="stack">
          <Story claim={claim} />
          <Items claim={claim} />
          <Documents claim={claim} />
        </div>
        <div className="stack">
          <DecisionPanel claim={claim} />
          {claim.status === "waiting_for_sign_off" && claim.decision && (
            <SignOffPanel
              claim={claim}
              payout={claim.decision.payout}
              onSignedOff={setData}
            />
          )}
          <AgentActivity
            claimId={claim.claim_id}
            working={claim.status === "in_progress"}
          />
          <PolicyPanel policyId={claim.policy_id} />
          <History customerId={claim.customer_id} />
        </div>
      </div>
    </>
  );
}
