"""Rebuild the UnderCover database from data/: uv run -m backend.seed"""

from backend import db


def main() -> None:
    counts = db.seed()
    print(
        f"Seeded {db.path()}:", ", ".join(f"{n} {table}" for table, n in counts.items())
    )


if __name__ == "__main__":
    main()
