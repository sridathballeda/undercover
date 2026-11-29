import { STATUS_LABELS } from "./format";
import type { Status } from "./types";

export function StatusBadge({ status }: Readonly<{ status: Status }>) {
  return <span className={`badge ${status}`}>{STATUS_LABELS[status]}</span>;
}

export function Problem() {
  return (
    <p className="problem" role="alert">
      The backend can't be reached. Check that it's running, then reload the
      page.
    </p>
  );
}
