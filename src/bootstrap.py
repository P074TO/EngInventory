"""Prepare a small demonstration catalog on the first launch."""

import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from .audit import record_event
from .db import init_db

_SAMPLE_ITEMS = (
    (
        "Digital Multimeter",
        "Measurement",
        "Demo Instruments",
        "DM-100",
        "DEMO-001",
        3,
        "Good",
        "Cabinet A",
    ),
    (
        "Soldering Station",
        "Electronics",
        "Demo Instruments",
        "SS-40",
        "DEMO-002",
        2,
        "Good",
        "Workbench B",
    ),
    (
        "Torque Wrench",
        "Hand Tools",
        "Demo Tools",
        "TW-25",
        "DEMO-003",
        1,
        "Damaged",
        "Service Shelf",
    ),
)


def create_demo_database(db_path: Path) -> None:
    """Publish a seeded database only after its schema and items are ready."""
    with TemporaryDirectory(dir=db_path.parent) as folder:
        staged_database = Path(folder) / db_path.name
        init_db(staged_database)
        with closing(sqlite3.connect(staged_database)) as connection:
            for item in _SAMPLE_ITEMS:
                cursor = connection.execute(
                    """
                    INSERT INTO items (
                        name, category, manufacturer, model, serial_no,
                        quantity, condition, storage_location, date_acquired
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, date('now'))
                    """,
                    item,
                )
                item_id = cursor.lastrowid
                assert item_id is not None
                record_event(connection, None, "add", item_id)
            connection.commit()

        # A failed setup leaves no partial database at the real path.
        staged_database.replace(db_path)
