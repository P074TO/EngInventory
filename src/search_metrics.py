"""Log catalog search times for the performance demonstration."""

import logging
from datetime import UTC, datetime
from pathlib import Path


def record_search_timing(
    db_path: Path, catalog_size: int, visible_rows: int, elapsed_ms: float
) -> None:
    """Append one timing sample without storing the query or matched data."""
    log_path = db_path.parent / "logs" / "search.log"
    try:
        log_path.parent.mkdir(exist_ok=True)
        with log_path.open("a", encoding="utf-8") as output:
            when = datetime.now(UTC).isoformat(timespec="milliseconds")
            output.write(
                f"{when} catalog_items={catalog_size} "
                f"visible_rows={visible_rows} elapsed_ms={elapsed_ms:.3f}\n"
            )
    except OSError as error:
        logging.getLogger(__name__).warning(
            "Could not write search timing: %s", error
        )
