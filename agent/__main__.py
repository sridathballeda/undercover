"""Run the UnderCover Agent: uv run -m agent CLM-1001"""

import argparse
import sys

from agent.claim_agent import run_claim


def main(argv: list[str]) -> None:
    parser = argparse.ArgumentParser(
        prog="uv run -m agent", description="Run the UnderCover Agent."
    )
    parser.add_argument("claim_id", help="work this one claim, in a run of its own")
    args = parser.parse_args(argv)
    print(run_claim(args.claim_id), flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
