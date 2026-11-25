"""Create or update all Vaultify tables (kept for older instructions).

Run from the backend folder:
    python -m app.db.init_db     the same as: python -m app.db.migrate
"""

from sqlalchemy import inspect

from app.db.migrate import current_revision, migrate
from app.db.session import engine


def main() -> None:
    result = migrate()
    table_names = sorted(inspect(engine).get_table_names())
    print(f"Database {result} (revision {current_revision()}). {len(table_names)} tables:")
    for name in table_names:
        print(f"  - {name}")


if __name__ == "__main__":
    main()
