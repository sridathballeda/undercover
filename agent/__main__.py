"""Run the UnderCover Agent: uv run -m agent [claim_id ...]

With claim ids, it decides those claims. Without, it works through every
waiting claim in the queue in turn.
"""

import sys
import uuid

from agent.main import backend, run, start_run


def waiting_claims() -> list[str]:
    """Return the ids of the claims waiting in the queue."""
    with backend() as client:
        claims = client.get("/api/claims").raise_for_status().json()
    return [c["claim_id"] for c in claims if c["status"] == "waiting"]


def main(claim_ids: list[str]) -> None:
    claim_ids = claim_ids or waiting_claims()
    run_id = start_run(len(claim_ids))
    for claim_id in claim_ids:
        print(f"{claim_id}: {run(claim_id, run_id, str(uuid.uuid4()))}", flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
