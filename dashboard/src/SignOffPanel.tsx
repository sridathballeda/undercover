import { useState } from "react";
import { api } from "./api";
import { money } from "./format";
import type { Claim } from "./types";
import { useData } from "./useData";

export function SignOffPanel({
  claim,
  payout,
  onSignedOff,
}: Readonly<{
  claim: Claim;
  payout: number;
  onSignedOff: (claim: Claim) => void;
}>) {
  const { data: handlers } = useData(api.handlers);
  const [handlerId, setHandlerId] = useState("");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");

  const signOff = () => {
    setBusy(true);
    setProblem("");
    api
      .signOff(claim.claim_id, handlerId)
      .then(onSignedOff, (error: unknown) => {
        setProblem(error instanceof Error ? error.message : String(error));
      })
      .finally(() => {
        setBusy(false);
      });
  };

  return (
    <section className="panel">
      <h2>Sign-off</h2>
      <p>
        The payout of <span className="mono">{money(payout)}</span> is over the
        limit, so a handler must sign it off before it's paid.
      </p>
      <div className="sign-off">
        <label>
          Handler
          <select
            value={handlerId}
            onChange={(event) => {
              setHandlerId(event.target.value);
            }}
          >
            <option value="">Choose your name</option>
            {handlers
              ?.filter((handler) => handler.can_approve_over_limit)
              .map((handler) => (
                <option key={handler.handler_id} value={handler.handler_id}>
                  {handler.name}
                </option>
              ))}
          </select>
        </label>
        <button type="button" disabled={!handlerId || busy} onClick={signOff}>
          Sign off and pay {money(payout)}
        </button>
      </div>
      {problem && (
        <p className="problem" role="alert">
          {problem}
        </p>
      )}
    </section>
  );
}
