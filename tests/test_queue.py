"""Verify FIFO order and empty-queue behavior."""

import unittest

from src.dsa.queue import Queue


class QueueTests(unittest.TestCase):
    """Exercise the waitlist queue's four required operations."""

    def test_empty_queue_reports_underflow(self) -> None:
        waitlist = Queue[int]()

        self.assertTrue(waitlist.is_empty())
        with self.assertRaisesRegex(IndexError, "empty queue"):
            waitlist.front()
        with self.assertRaisesRegex(IndexError, "empty queue"):
            waitlist.dequeue()

    def test_front_does_not_remove_and_dequeue_is_fifo(self) -> None:
        waitlist = Queue[int]()
        for request_id in (8, 2, 5):
            waitlist.enqueue(request_id)

        self.assertFalse(waitlist.is_empty())
        self.assertEqual(waitlist.front(), 8)
        self.assertEqual(waitlist.front(), 8)
        self.assertEqual(waitlist.dequeue(), 8)
        self.assertEqual(waitlist.front(), 2)
        self.assertEqual(waitlist.dequeue(), 2)
        self.assertEqual(waitlist.dequeue(), 5)
        self.assertTrue(waitlist.is_empty())

    def test_new_entry_goes_after_existing_entries(self) -> None:
        waitlist = Queue[str]()
        waitlist.enqueue("First")
        waitlist.enqueue("Second")
        self.assertEqual(waitlist.dequeue(), "First")

        waitlist.enqueue("Third")
        self.assertEqual(waitlist.dequeue(), "Second")
        self.assertEqual(waitlist.dequeue(), "Third")
        self.assertTrue(waitlist.is_empty())

    def test_queue_can_be_reused_after_draining(self) -> None:
        waitlist = Queue[int]()
        waitlist.enqueue(1)
        self.assertEqual(waitlist.dequeue(), 1)
        self.assertTrue(waitlist.is_empty())

        waitlist.enqueue(2)
        self.assertEqual(waitlist.front(), 2)
        self.assertEqual(waitlist.dequeue(), 2)
        self.assertTrue(waitlist.is_empty())

    def test_none_and_duplicate_values_are_valid_entries(self) -> None:
        waitlist = Queue[int | None]()
        waitlist.enqueue(None)
        waitlist.enqueue(3)
        waitlist.enqueue(3)

        self.assertFalse(waitlist.is_empty())
        self.assertIsNone(waitlist.front())
        self.assertIsNone(waitlist.dequeue())
        self.assertEqual(waitlist.dequeue(), 3)
        self.assertEqual(waitlist.dequeue(), 3)
        self.assertTrue(waitlist.is_empty())
