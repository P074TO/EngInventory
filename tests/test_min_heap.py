"""Verify heap construction and extraction by loan priority."""

import unittest
from datetime import date

from src.dsa.min_heap import MinHeap


class MinHeapTests(unittest.TestCase):
    """Exercise each heap operation and ordering with equal due dates."""

    def test_empty_heap_reports_underflow_and_can_be_reused(self) -> None:
        heap = MinHeap[int, str]()
        self.assertTrue(heap.is_empty())
        with self.assertRaisesRegex(IndexError, "empty heap"):
            heap.extract_min()

        heap.insert(1, "First")
        self.assertFalse(heap.is_empty())
        self.assertEqual(heap.extract_min(), "First")
        self.assertTrue(heap.is_empty())
        heap.insert(2, "Second")
        self.assertEqual(heap.extract_min(), "Second")

    def test_insert_and_extract_can_be_interleaved(self) -> None:
        heap = MinHeap[int, int]()
        for key in (9, 5, 7, 3, 1, 4):
            heap.insert(key, key)

        self.assertEqual(heap.extract_min(), 1)
        heap.insert(0, 0)
        self.assertEqual(heap.extract_min(), 0)
        self.assertEqual(heap.extract_min(), 3)
        self.assertEqual([heap.extract_min() for _ in range(4)], [4, 5, 7, 9])

    def test_heapify_replaces_entries_and_copies_the_input(self) -> None:
        heap = MinHeap[int, str]()
        heap.insert(0, "Discarded")
        entries = [(4, "Fourth"), (2, "Second"), (1, "First"), (3, "Third")]
        heap.heapify(entries)
        self.assertEqual([key for key, _ in entries], [4, 2, 1, 3])
        entries.clear()

        self.assertEqual(
            [heap.extract_min() for _ in range(4)],
            ["First", "Second", "Third", "Fourth"],
        )
        self.assertTrue(heap.is_empty())

    def test_heapify_accepts_iterators_and_empty_input(self) -> None:
        heap = MinHeap[int, int]()
        expected = list(range(64))
        heap.heapify((key, key) for key in reversed(expected))
        self.assertEqual([heap.extract_min() for _ in expected], expected)

        heap.insert(1, 1)
        heap.heapify([])
        self.assertTrue(heap.is_empty())
        with self.assertRaises(IndexError):
            heap.extract_min()

    def test_due_dates_tie_break_by_loan_id(self) -> None:
        heap = MinHeap[tuple[date, int], int]()
        earlier = date(2026, 11, 20)
        later = date(2026, 11, 24)
        heap.heapify([((later, 2), 2), ((earlier, 9), 9), ((earlier, 4), 4)])
        heap.insert((earlier, 7), 7)
        self.assertEqual([heap.extract_min() for _ in range(4)], [4, 7, 9, 2])

    def test_equal_keys_do_not_compare_values(self) -> None:
        first, second, third = object(), object(), object()
        heap = MinHeap[int, object]()
        heap.heapify([(1, first), (1, second)])
        heap.insert(1, third)
        self.assertEqual(
            {heap.extract_min() for _ in range(3)}, {first, second, third}
        )
        self.assertTrue(heap.is_empty())
