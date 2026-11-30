"""Verify name-prefix lookup and removal in the inventory trie."""

import unittest

from src.dsa.trie import Trie


class TrieTests(unittest.TestCase):
    """Exercise lookup, case-folding, duplicate names, and pruning."""

    def test_empty_trie_and_empty_name(self) -> None:
        trie = Trie()

        self.assertEqual(trie.search_prefix(""), [])
        self.assertEqual(trie.search_prefix("lab"), [])
        self.assertFalse(trie.remove("lab", 1))
        with self.assertRaisesRegex(ValueError, "empty"):
            trie.insert("", 1)

    def test_prefix_search_orders_matching_names(self) -> None:
        trie = Trie()
        trie.insert("Laboratory clamp", 4)
        trie.insert("Lab stand", 2)
        trie.insert("Lab", 3)
        trie.insert("Caliper", 1)

        self.assertEqual(trie.search_prefix("LAB"), [3, 2, 4])
        self.assertEqual(trie.search_prefix("lab "), [2])
        self.assertEqual(trie.search_prefix("stand"), [])
        self.assertEqual(trie.search_prefix(""), [1, 3, 2, 4])

    def test_duplicate_names_keep_distinct_ids(self) -> None:
        trie = Trie()
        trie.insert("Lab stand", 7)
        trie.insert("LAB STAND", 3)
        trie.insert("lab stand", 7)

        self.assertEqual(trie.search_prefix("lab"), [3, 7])
        self.assertTrue(trie.remove("Lab stand", 3))
        self.assertFalse(trie.remove("Lab stand", 3))
        self.assertEqual(trie.search_prefix("lab"), [7])

    def test_remove_preserves_other_names_and_prunes_empty_branches(
        self,
    ) -> None:
        trie = Trie()
        trie.insert("Lab", 1)
        trie.insert("Lab stand", 2)
        trie.insert("Label printer", 3)

        self.assertTrue(trie.remove("Lab", 1))
        self.assertEqual(trie.search_prefix("lab"), [2, 3])
        self.assertTrue(trie.remove("Label printer", 3))
        self.assertEqual(trie.search_prefix("label"), [])
        self.assertEqual(trie.search_prefix("lab"), [2])
        self.assertTrue(trie.remove("Lab stand", 2))
        self.assertEqual(trie.search_prefix("lab"), [])
        self.assertEqual(len(trie._root.children), 0)

    def test_unicode_casefold_matches_folded_prefix(self) -> None:
        trie = Trie()
        trie.insert("Straße Gauge", 1)

        self.assertEqual(trie.search_prefix("STRASSE"), [1])
        self.assertTrue(trie.remove("STRASSE GAUGE", 1))
        self.assertEqual(trie.search_prefix("str"), [])

    def test_long_name_can_be_searched_and_removed(self) -> None:
        trie = Trie()
        name = "a" * 1500
        trie.insert(name, 1)

        self.assertEqual(trie.search_prefix("a"), [1])
        self.assertTrue(trie.remove(name, 1))
        self.assertEqual(trie.search_prefix("a"), [])
