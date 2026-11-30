"""Verify report row ordering and merge sort stability."""

import unittest

from src.dsa.merge_sort import merge_sort


class MergeSortTests(unittest.TestCase):
    """Exercise boundaries, ordering, and preservation of equal-key rows."""

    def test_empty_input_returns_empty_list(self) -> None:
        rows: list[int] = []
        self.assertEqual(merge_sort(rows, key=int), [])

    def test_single_row_returns_a_new_list(self) -> None:
        rows = ["Multimeter"]
        result = merge_sort(rows, key=str.casefold)
        self.assertEqual(result, rows)
        self.assertIsNot(result, rows)

    def test_numeric_key_orders_uneven_halves_without_changing_input(
        self,
    ) -> None:
        rows = [("A", 8), ("B", -1), ("C", 10), ("D", 4), ("E", 2)]
        original = rows.copy()
        ordered = merge_sort(rows, key=lambda row: row[1])

        self.assertEqual(
            ordered, [rows[1], rows[4], rows[3], rows[0], rows[2]]
        )
        self.assertEqual(rows, original)

    def test_equal_keys_keep_original_order_across_halves(self) -> None:
        rows = [
            {"item": "Meter", "id": "4"},
            {"item": "Caliper", "id": "7"},
            {"item": "meter", "id": "2"},
            {"item": "caliper", "id": "5"},
            {"item": "METER", "id": "1"},
        ]
        ordered = merge_sort(rows, key=lambda row: row["item"].casefold())

        self.assertEqual(
            [row["id"] for row in ordered], ["7", "5", "4", "2", "1"]
        )

    def test_generator_keys_are_evaluated_once_per_row(self) -> None:
        evaluated: list[str] = []

        def name_length(name: str) -> int:
            evaluated.append(name)
            return len(name)

        names = ("Meter", "Caliper", "Probe", "Saw")
        ordered = merge_sort(iter(names), key=name_length)

        self.assertEqual(evaluated, list(names))
        self.assertEqual(ordered, ["Saw", "Meter", "Probe", "Caliper"])
