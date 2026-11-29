"""Verify exact lookup and insertion boundaries in sorted sequences."""

import unittest
from datetime import date

from src.dsa.binary_search import binary_search, lower_bound


class BinarySearchTests(unittest.TestCase):
    """Cover both lookups, including duplicate keys and empty input."""

    def test_empty_sequence(self) -> None:
        values: list[int] = []
        self.assertEqual(lower_bound(values, 1, key=int), 0)
        self.assertIsNone(binary_search(values, 1, key=int))

    def test_single_value_can_match_or_bound_either_side(self) -> None:
        values = (5,)
        self.assertEqual(binary_search(values, 5, key=int), 0)
        self.assertIsNone(binary_search(values, 4, key=int))
        self.assertIsNone(binary_search(values, 6, key=int))
        self.assertEqual(lower_bound(values, 4, key=int), 0)
        self.assertEqual(lower_bound(values, 6, key=int), 1)

    def test_lookup_at_both_ends_and_between_values(self) -> None:
        values = [-4, 1, 5, 9, 15]
        self.assertEqual(binary_search(values, -4, key=int), 0)
        self.assertEqual(binary_search(values, 15, key=int), 4)
        self.assertIsNone(binary_search(values, 6, key=int))
        self.assertEqual(lower_bound(values, 6, key=int), 3)
        self.assertEqual(lower_bound(values, 20, key=int), len(values))

    def test_duplicate_keys_return_the_first_matching_record(self) -> None:
        early = date(2026, 11, 25)
        later = date(2026, 11, 27)
        rows = [(8, early), (4, later), (6, later), (9, later)]

        def due_date(row: tuple[int, date]) -> date:
            return row[1]

        self.assertEqual(binary_search(rows, later, key=due_date), 1)
        self.assertEqual(lower_bound(rows, later, key=due_date), 1)
        self.assertEqual(
            lower_bound(rows, date(2026, 11, 26), key=due_date), 1
        )

    def test_search_checks_logarithmically_many_keys(self) -> None:
        values = range(0, 8192, 2)
        checked: list[int] = []

        def record_key(value: int) -> int:
            checked.append(value)
            return value

        self.assertEqual(binary_search(values, 2000, key=record_key), 1000)
        self.assertLessEqual(len(checked), len(values).bit_length() + 1)
