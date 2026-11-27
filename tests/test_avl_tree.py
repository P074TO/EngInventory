"""Verify search-tree order, rotations, and stored heights."""

import unittest

from src.dsa.avl_tree import AVLTree, _Node


class AVLTreeTests(unittest.TestCase):
    """Exercise the required operations and the AVL balance invariant."""

    def assert_avl_subtree(self, node: _Node[int, int] | None) -> int:
        """Check every balance factor and return the subtree height."""
        if node is None:
            return 0

        left_height = self.assert_avl_subtree(node.left)
        right_height = self.assert_avl_subtree(node.right)
        height = 1 + max(left_height, right_height)
        self.assertLessEqual(abs(left_height - right_height), 1)
        self.assertEqual(node.height, height)
        return height

    def test_empty_tree(self) -> None:
        tree = AVLTree[int, int]()

        self.assertEqual(tree.in_order_traversal(), [])
        self.assertEqual(tree.range_query(1, 5), [])
        self.assertFalse(tree.delete(1))

    def test_all_four_insertion_rotations(self) -> None:
        for keys in ((3, 2, 1), (1, 2, 3), (3, 1, 2), (1, 3, 2)):
            with self.subTest(insertion_order=keys):
                tree = AVLTree[int, int]()
                for key in keys:
                    tree.insert(key, key)

                root = tree._root
                assert root is not None
                self.assertEqual(root.key, 2)
                self.assertEqual(self.assert_avl_subtree(root), 2)
                self.assertEqual(tree.in_order_traversal(), [1, 2, 3])

    def test_equal_names_sort_by_item_id_and_keys_can_be_updated(self) -> None:
        tree = AVLTree[tuple[str, int], str]()
        tree.insert(("multimeter", 7), "Item 7")
        tree.insert(("multimeter", 2), "Item 2")
        tree.insert(("caliper", 5), "Item 5")
        tree.insert(("multimeter", 2), "Updated item 2")

        self.assertEqual(
            tree.in_order_traversal(), ["Item 5", "Updated item 2", "Item 7"]
        )
        self.assertEqual(
            tree.range_query(("multimeter", 0), ("multimeter", 10)),
            ["Updated item 2", "Item 7"],
        )

    def test_range_query_includes_endpoints(self) -> None:
        tree = AVLTree[int, int]()
        for key in (4, 7, 1, 5, 2):
            tree.insert(key, key)

        self.assertEqual(tree.range_query(2, 5), [2, 4, 5])
        self.assertEqual(tree.range_query(4, 4), [4])
        self.assertEqual(tree.range_query(3, 3), [])
        self.assertEqual(tree.range_query(6, 2), [])

    def test_delete_nodes_with_two_one_or_zero_children(self) -> None:
        tree = AVLTree[int, int]()
        for key in (4, 2, 6, 1, 3, 5, 7, 8):
            tree.insert(key, key)

        self.assertTrue(tree.delete(4))
        self.assertTrue(tree.delete(7))
        self.assertTrue(tree.delete(1))
        self.assertFalse(tree.delete(4))
        self.assertEqual(tree.in_order_traversal(), [2, 3, 5, 6, 8])
        self.assert_avl_subtree(tree._root)

    def test_sorted_inserts_and_repeated_deletes_keep_balance(self) -> None:
        tree = AVLTree[int, int]()
        for key in range(128):
            tree.insert(key, key)

        self.assert_avl_subtree(tree._root)
        for key in range(0, 128, 2):
            self.assertTrue(tree.delete(key))
            self.assert_avl_subtree(tree._root)

        self.assertEqual(tree.in_order_traversal(), list(range(1, 128, 2)))
        for key in range(1, 128, 2):
            self.assertTrue(tree.delete(key))

        self.assertEqual(tree.in_order_traversal(), [])
        self.assertIsNone(tree._root)
