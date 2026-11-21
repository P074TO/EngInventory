import sqlite3
from contextlib import closing
from pathlib import Path


def init_db(db_path: Path) -> None:
    """
    Create the SQLite database and apply the bundled schema.

    Create missing parent directories and preserve existing items when rerun.
    With a fixed schema, initialization takes O(1) time with respect to the
    number of inventory items.
    """
    db_path.parent.mkdir(parents=True, exist_ok=True)

    schema_path = Path(__file__).with_name("schema.sql")
    schema_sql = schema_path.read_text(encoding="utf-8")

    with closing(sqlite3.connect(db_path)) as connection:
        connection.executescript(schema_sql)
