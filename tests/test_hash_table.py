"""Verify the custom hash table with integer IDs and string serial numbers."""

import unittest

from src.dsa.hash_table import HashTable


class HashTableTests(unittest.TestCase):
    """Exercise lookup, collisions, deletion, and growth."""

    def test_missing_key(self) -> None:
        table = HashTable[int, str]()

        self.assertIsNone(table.get(42))
        self.assertFalse(table.contains(42))
        self.assertFalse(table.delete(42))

    def test_integer_id_and_string_serial_are_distinct_keys(self) -> None:
        table = HashTable[int | str, str]()
        table.insert(42, "ID match")
        table.insert("42", "Serial match")

        self.assertEqual(table.get(42), "ID match")
        self.assertEqual(table.get("42"), "Serial match")
        self.assertTrue(table.contains(42))
        self.assertTrue(table.contains("42"))

    def test_update_and_delete_keys_that_share_a_bucket(self) -> None:
        table = HashTable[int, str](initial_capacity=4)
        table.insert(1, "Multimeter")
        table.insert(5, "Caliper")
        table.insert(9, "Oscilloscope")

        table.insert(5, "Digital caliper")
        self.assertEqual(table.get(5), "Digital caliper")
        self.assertTrue(table.delete(5))
        self.assertFalse(table.contains(5))
        self.assertIsNone(table.get(5))
        self.assertEqual(table.get(1), "Multimeter")
        self.assertEqual(table.get(9), "Oscilloscope")

    def test_colliding_serials_remain_separate(self) -> None:
        table = HashTable[str, int]()
        # These two serials have the same polynomial hash.
        table.insert("Aa", 1)
        table.insert("BB", 2)

        self.assertEqual(table.get("Aa"), 1)
        self.assertEqual(table.get("BB"), 2)
        self.assertTrue(table.delete("Aa"))
        self.assertEqual(table.get("BB"), 2)

    def test_growth_preserves_entries(self) -> None:
        table = HashTable[int, int](initial_capacity=1)
        for item_id in range(128):
            table.insert(item_id, item_id * 2)

        self.assertEqual(
            [table.get(item_id) for item_id in range(128)],
            [item_id * 2 for item_id in range(128)],
        )
        self.assertTrue(table.delete(127))
        self.assertEqual(table.get(0), 0)
        self.assertIsNone(table.get(127))

    def test_none_value_can_still_be_present(self) -> None:
        table = HashTable[int, None]()
        table.insert(1, None)

        self.assertIsNone(table.get(1))
        self.assertTrue(table.contains(1))
        self.assertFalse(table.contains(2))

    def test_initial_capacity_must_be_positive(self) -> None:
        for capacity in (0, -1):
            with (
                self.subTest(capacity=capacity),
                self.assertRaisesRegex(ValueError, "positive integer"),
            ):
                HashTable[int, str](initial_capacity=capacity)
