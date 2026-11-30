"""Character trie for case-insensitive inventory name prefixes.

Operation          Time
insert, remove     O(L b + d)
search_prefix      O(P b + s + k)

L and P are the case-folded name and prefix lengths, b is the maximum
number of children at a node, and d is the number of IDs for one name.
A prefix search visits s matching subtree nodes and returns k IDs.
Storage is O(t + n) for t character nodes and n indexed item IDs.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(slots=True)
class _Node:
    children: list[tuple[str, _Node]] = field(default_factory=list)
    item_ids: list[int] = field(default_factory=list)


class Trie:
    """Index item names by character and keep all IDs for a shared name."""

    def __init__(self) -> None:
        """Start with an empty root."""
        self._root = _Node()

    def insert(self, name: str, item_id: int) -> None:
        """Index an item under a nonempty name, once per name and ID."""
        if not name:
            raise ValueError("Item name must not be empty.")

        node = self._root
        for character in name.casefold():
            index, child = self._find_child(node, character)
            if child is None:
                child = _Node()
                node.children.insert(index, (character, child))
            node = child

        # Keep matching names ordered by ID, even when indexed out of order.
        for index, existing_id in enumerate(node.item_ids):
            if existing_id == item_id:
                return
            if existing_id > item_id:
                node.item_ids.insert(index, item_id)
                return
        node.item_ids.append(item_id)

    def search_prefix(self, prefix: str) -> list[int]:
        """Return matching IDs ordered by name, then ID for equal names."""
        node = self._root
        for character in prefix.casefold():
            _, child = self._find_child(node, character)
            if child is None:
                return []
            node = child

        matches: list[int] = []
        pending = [node]
        while pending:
            current = pending.pop()
            matches.extend(current.item_ids)
            # A stack visits the last child pushed first.
            pending.extend(child for _, child in reversed(current.children))
        return matches

    def remove(self, name: str, item_id: int) -> bool:
        """Remove one name and ID pair and report whether it existed."""
        path: list[tuple[_Node, int]] = []
        node = self._root
        for character in name.casefold():
            index, child = self._find_child(node, character)
            if child is None:
                return False
            path.append((node, index))
            node = child

        try:
            node.item_ids.remove(item_id)
        except ValueError:
            return False

        # Prune empty branches without removing shared prefixes.
        for parent, index in reversed(path):
            if node.item_ids or node.children:
                break
            del parent.children[index]
            node = parent
        return True

    @staticmethod
    def _find_child(node: _Node, character: str) -> tuple[int, _Node | None]:
        """Find a child or the position where it belongs in order."""
        for index, (label, child) in enumerate(node.children):
            if label == character:
                return index, child
            if label > character:
                return index, None
        return len(node.children), None
