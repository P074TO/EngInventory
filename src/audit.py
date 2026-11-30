"""Record committed inventory changes and export them to the application log."""

import json
import logging
import sqlite3
from contextlib import closing, suppress
from pathlib import Path
from tempfile import NamedTemporaryFile

from .accounts_db import Account


def record_event(
    connection: sqlite3.Connection,
    actor: Account | None,
    action: str,
    record_id: int,
) -> None:
    """Insert one audit event in the caller's transaction."""
    connection.execute(
        "INSERT INTO audit_events (actor, action, record_id) VALUES (?, ?, ?)",
        (
            actor.login_name if actor is not None else "system",
            action,
            record_id,
        ),
    )


def sync_audit_log(db_path: Path) -> None:
    """Write committed events to app.log in O(n) time for n events."""
    logs = db_path.parent / "logs"
    path: Path | None = None
    try:
        logs.mkdir(exist_ok=True)
        with (
            closing(sqlite3.connect(db_path)) as connection,
            NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=logs, delete=False
            ) as output,
        ):
            path = Path(output.name)
            for when, user, action, record_id in connection.execute(
                "SELECT occurred_at, actor, action, record_id FROM audit_events ORDER BY event_id"
            ):
                event = {
                    "timestamp_utc": when,
                    "user": user,
                    "action": action,
                    "record_id": record_id,
                }
                output.write(json.dumps(event) + "\n")
        path.replace(logs / "app.log")
    except (OSError, sqlite3.Error) as error:
        # SQLite retains the events for retry on the next change or launch.
        logging.getLogger(__name__).warning(
            "Could not write the audit log: %s", error
        )
    finally:
        if path is not None:
            with suppress(OSError):
                path.unlink(missing_ok=True)
