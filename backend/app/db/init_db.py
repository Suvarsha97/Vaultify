"""Create (or recreate) all Vaultify tables.

Run from the backend folder:
    python -m app.db.init_db           create any missing tables
    python -m app.db.init_db --reset   drop everything and create fresh (deletes data!)
"""

import argparse

from sqlalchemy import inspect

from app.db import models  # noqa: F401  (importing registers every table on Base)
from app.db.base import Base
from app.db.session import engine


def main() -> None:
    parser = argparse.ArgumentParser(description="Create the Vaultify tables.")
    parser.add_argument("--reset", action="store_true", help="drop all tables first")
    args = parser.parse_args()

    if args.reset:
        Base.metadata.drop_all(engine)
        print("Dropped all tables.")

    Base.metadata.create_all(engine)

    table_names = sorted(inspect(engine).get_table_names())
    print(f"{len(table_names)} tables ready:")
    for name in table_names:
        print(f"  - {name}")


if __name__ == "__main__":
    main()
