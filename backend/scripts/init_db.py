from __future__ import annotations

from app.db import engine
from app.migrations import run_migrations


def main() -> None:
    run_migrations(engine)
    print("Migrations applied successfully.")


if __name__ == "__main__":
    main()

