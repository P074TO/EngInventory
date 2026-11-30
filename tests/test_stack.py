"""Verify LIFO ordering and empty-stack behavior."""

import unittest

from src.dsa.stack import Stack


class StackTests(unittest.TestCase):
    """Exercise the operations used to track completed returns."""

    def test_empty_stack_reports_underflow(self) -> None:
        returns = Stack[int]()
        self.assertTrue(returns.is_empty())
        with self.assertRaisesRegex(IndexError, "empty stack"):
            returns.peek()
        with self.assertRaisesRegex(IndexError, "empty stack"):
            returns.pop()
        self.assertTrue(returns.is_empty())

    def test_pop_returns_newest_loan_id_first(self) -> None:
        returns = Stack[int]()
        for loan_id in (7, 2, 9):
            returns.push(loan_id)

        self.assertFalse(returns.is_empty())
        self.assertEqual(returns.pop(), 9)
        self.assertEqual(returns.pop(), 2)
        self.assertEqual(returns.pop(), 7)
        self.assertTrue(returns.is_empty())

    def test_peek_preserves_the_entry_until_pop(self) -> None:
        returns = Stack[int]()
        returns.push(4)
        returns.push(6)

        self.assertEqual(returns.peek(), 6)
        self.assertEqual(returns.peek(), 6)
        self.assertEqual(returns.pop(), 6)
        self.assertEqual(returns.peek(), 4)
        returns.push(8)
        self.assertEqual(returns.pop(), 8)
        self.assertEqual(returns.pop(), 4)

    def test_none_and_duplicate_values_are_preserved(self) -> None:
        returns = Stack[int | None]()
        returns.push(None)
        returns.push(2)
        returns.push(2)

        self.assertEqual(returns.pop(), 2)
        self.assertEqual(returns.pop(), 2)
        self.assertFalse(returns.is_empty())
        self.assertIsNone(returns.peek())
        self.assertIsNone(returns.pop())
        self.assertTrue(returns.is_empty())

    def test_stack_can_be_reused_after_draining(self) -> None:
        returns = Stack[str]()
        returns.push("First")
        self.assertEqual(returns.pop(), "First")
        self.assertTrue(returns.is_empty())

        returns.push("Second")
        self.assertEqual(returns.peek(), "Second")
        self.assertEqual(returns.pop(), "Second")
        self.assertTrue(returns.is_empty())
