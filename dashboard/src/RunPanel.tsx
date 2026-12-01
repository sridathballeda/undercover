import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { api } from "./api";
import { TODO_LABELS, dateTime } from "./format";
import type { Run, Todo } from "./types";
import { POLL_MS, useData } from "./useData";

/** How far the run has got: a count, and a bar with a segment per item. */
function Tally({ todos }: Readonly<{ todos: Todo[] }>) {
  const done = todos.filter((todo) => todo.status === "done").length;
  const left = todos.filter((todo) => todo.status === "left_for_handler");
  return (
    <>
      <p className="tally">
        {done} of {todos.length} done
        {left.length > 0 && `, ${String(left.length)} left for a handler`}
      </p>
      <div className="bar" aria-hidden="true" data-testid="bar">
        {todos.map((todo, index) => (
          <span
            key={`${String(index)}-${todo.content}`}
            className={`segment ${todo.status}`}
          />
        ))}
      </div>
    </>
  );
}

function Progress({ run }: Readonly<{ run: Run }>) {
  const claims = run.max_claims === 1 ? "claim" : "claims";
  return (
    <p className="muted">
      Started <span className="mono">{dateTime(run.started_at)}</span>, up to{" "}
      <span className="mono">{run.max_claims}</span> {claims}.{" "}
      {run.finished_at ? (
        <>
          Finished <span className="mono">{dateTime(run.finished_at)}</span>.
        </>
      ) : (
        <span className="working">The agent is working through the queue.</span>
      )}
    </p>
  );
}

/** The agent's latest run: its to-do list as it goes, then its summary. */
export function RunPanel() {
  const { data: run } = useData(api.latestRun, POLL_MS);

  if (run === undefined) return null;

  return (
    <section className="panel run" aria-label="The agent's latest run">
      <h2>The agent's latest run</h2>
      {run ? (
        <>
          <Progress run={run} />
          {run.todos.length > 0 && (
            <>
              <Tally todos={run.todos} />
              <ol className="todos" aria-label="To-do list">
                {run.todos.map((todo, index) => (
                  <li key={`${String(index)}-${todo.content}`} className="todo">
                    <span className={`badge ${todo.status}`}>
                      {TODO_LABELS[todo.status]}
                    </span>
                    <span>{todo.content}</span>
                  </li>
                ))}
              </ol>
            </>
          )}
          {run.summary && (
            <div className="markdown summary" aria-label="Summary">
              <Markdown remarkPlugins={[remarkGfm]}>{run.summary}</Markdown>
            </div>
          )}
        </>
      ) : (
        <p className="muted">The agent hasn't run yet.</p>
      )}
    </section>
  );
}
