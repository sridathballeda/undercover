"""Run the UnderCover Agent.

uv run -m agent            works every waiting claim
uv run -m agent --max 5    works up to five claims, leaving the rest waiting
uv run -m agent CLM-1001   works one named claim
"""

import argparse
import sys

from agent import api
from agent.claim_agent import run_claim
from agent.queue_agent import run_queue


def show(line: str) -> None:
    print(line, flush=True)


def main(argv: list[str]) -> None:
    parser = argparse.ArgumentParser(
        prog="uv run -m agent", description="Run the UnderCover Agent."
    )
    parser.add_argument(
        "claim_id", nargs="?", help="work this one claim, in a run of its own"
    )
    parser.add_argument(
        "--max", type=int, dest="max_claims", help="work at most this many claims"
    )
    args = parser.parse_args(argv)
    if args.claim_id:
        show(run_claim(args.claim_id))
        return
    waiting = [c for c in api.get("/api/claims") if c["status"] == "waiting"]
    max_claims = args.max_claims or len(waiting)
    if not waiting:
        show("No claims are waiting.")
        return
    show(run_queue(max_claims, on_line=show))


if __name__ == "__main__":
    main(sys.argv[1:])
