import { useCallback } from "react";
import { api } from "./api";
import { clock } from "./format";
import type { Step } from "./types";
import { POLL_MS, useData } from "./useData";

/** Show JSON laid out for reading, and anything else as it is. */
function readable(detail: string): string {
  try {
    return JSON.stringify(JSON.parse(detail), null, 2);
  } catch {
    return detail;
  }
}

function StepBody({ step }: Readonly<{ step: Step }>) {
  if (
    step.kind === "message" ||
    step.kind === "failure" ||
    step.label === "Refused"
  )
    return (
      <div>
        <strong>{step.label}</strong>
        <p>{step.detail.replace(/^Refused: /, "")}</p>
      </div>
    );
  return (
    <details>
      <summary>{step.label}</summary>
      <pre>{readable(step.detail)}</pre>
    </details>
  );
}

export function AgentActivity({
  claimId,
  working,
}: Readonly<{ claimId: string; working: boolean }>) {
  const load = useCallback(() => api.steps(claimId), [claimId]);
  const { data: steps } = useData(load, POLL_MS);

  return (
    <section className="panel">
      <h2>Agent activity</h2>
      {working && (
        <p className="working">The agent is working on this claim.</p>
      )}
      {steps?.length ? (
        <ol className="steps">
          {steps.map((step) => (
            <li
              key={step.step_id}
              className={`step ${step.kind}${step.label === "Refused" ? " refused" : ""}`}
            >
              <span className="mono time">{clock(step.created_at)}</span>
              <StepBody step={step} />
            </li>
          ))}
        </ol>
      ) : (
        <p className="muted">The agent hasn't started on this claim.</p>
      )}
    </section>
  );
}
