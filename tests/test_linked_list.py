"""Verify linked-list traversal and removal at each position."""

import unittest

from src.dsa.linked_list import LinkedList


class LinkedListTests(unittest.TestCase):
    """Exercise active-loan inserts, removal, and empty-list behavior."""

    def test_empty_list(self) -> None:
        loans = LinkedList[str]()

        self.assertEqual(list(loans.traverse()), [])
        self.assertFalse(loans.remove(1))

    def test_insert_keeps_input_order(self) -> None:
        loans = LinkedList[str]()
        loans.insert(7, "Multimeter")
        loans.insert(2, "Caliper")
        loans.insert(5, "Bench supply")

        self.assertEqual(
            list(loans.traverse()), ["Multimeter", "Caliper", "Bench supply"]
        )
        self.assertFalse(loans.remove(20))

    def test_remove_head_and_middle(self) -> None:
        loans = LinkedList[int]()
        for loan_id in range(1, 5):
            loans.insert(loan_id, loan_id)

        self.assertTrue(loans.remove(1))
        self.assertEqual(list(loans.traverse()), [2, 3, 4])
        self.assertTrue(loans.remove(3))
        self.assertEqual(list(loans.traverse()), [2, 4])
        self.assertFalse(loans.remove(3))

    def test_remove_tail_then_insert_again(self) -> None:
        loans = LinkedList[str]()
        loans.insert(1, "Multimeter")
        loans.insert(2, "Caliper")

        self.assertTrue(loans.remove(2))
        loans.insert(3, "Power supply")
        self.assertEqual(
            list(loans.traverse()), ["Multimeter", "Power supply"]
        )

    def test_list_can_be_reused_after_removing_its_only_entry(self) -> None:
        loans = LinkedList[str]()
        loans.insert(1, "Lab stand")

        self.assertTrue(loans.remove(1))
        self.assertEqual(list(loans.traverse()), [])
        loans.insert(2, "Lab clamp")
        self.assertEqual(list(loans.traverse()), ["Lab clamp"])
        self.assertFalse(loans.remove(1))

    def test_remove_only_the_first_entry_with_a_shared_key(self) -> None:
        loans = LinkedList[str]()
        loans.insert(7, "First")
        loans.insert(7, "Second")

        self.assertTrue(loans.remove(7))
        self.assertEqual(list(loans.traverse()), ["Second"])
        self.assertTrue(loans.remove(7))
        self.assertFalse(loans.remove(7))
