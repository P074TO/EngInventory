"""Summarize loan activity and current use of serviceable stock."""

import sqlite3
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

from .inventory_db import list_items


@dataclass(frozen=True, slots=True)
class InventoryStatistics:
    """Hold dashboard totals and ranked equipment."""

    serviceable_units: int
    borrowed_units: int
    most_borrowed: list[tuple[str, int]]

    @property
    def utilization(self) -> float | None:
        """Give the percent of serviceable stock currently on loan."""
        if self.serviceable_units == 0:
            return None
        return 100 * self.borrowed_units / self.serviceable_units


def read_inventory_statistics(db_path: Path) -> InventoryStatistics:
    """Rank ten items by lifetime loan count and summarize current stock."""
    items = list_items(db_path)
    serviceable = sum(item["good_quantity"] for item in items)
    borrowed = sum(
        item["good_quantity"] - item["unloaned_good_quantity"]
        for item in items
    )
    query = """
        SELECT items.name, COUNT(*) AS loan_count
        FROM loans
        JOIN items USING (item_id)
        GROUP BY item_id
        ORDER BY loan_count DESC, items.name COLLATE NOCASE, item_id
        LIMIT 10
    """
    with closing(sqlite3.connect(db_path)) as connection:
        ranking = connection.execute(query).fetchall()
    return InventoryStatistics(serviceable, borrowed, ranking)
