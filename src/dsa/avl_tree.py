"""AVL tree for sorted browsing and bounded queries.

Complexity for constant-time key comparisons:

Operation                         Time
insert, delete                    O(log n)
single rotation                   O(1)
in_order_traversal                O(n)
range_query                       O(log n + k)

The tree stores O(n) entries. Traversals use O(log n) stack space
in addition to the result list. Here k is the number of range matches.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Generic, Protocol, Self, TypeVar


class _OrderedKey(Protocol):
    """Support comparisons with other keys of the same type."""

    def __lt__(self, other: Self, /) -> bool: ...


Key = TypeVar("Key", bound=_OrderedKey)
Value = TypeVar("Value")


@dataclass(slots=True)
class _Node(Generic[Key, Value]):
    key: Key
    value: Value
    left: _Node[Key, Value] | None = None
    right: _Node[Key, Value] | None = None
    height: int = 1


class AVLTree(Generic[Key, Value]):
    """Store values by key in a height-balanced search tree."""

    def __init__(self) -> None:
        """Start with an empty tree."""
        self._root: _Node[Key, Value] | None = None

    def insert(self, key: Key, value: Value) -> None:
        """Insert a key or replace the value at an existing key."""
        self._root = self._insert(self._root, key, value)

    def delete(self, key: Key) -> bool:
        """Remove the key and report whether it existed."""
        self._root, removed = self._delete(self._root, key)
        return removed

    def in_order_traversal(self) -> list[Value]:
        """Return all values in ascending key order."""
        values: list[Value] = []
        self._collect_values(self._root, values)
        return values

    def range_query(self, lower: Key, upper: Key) -> list[Value]:
        """Return values from lower through upper in ascending key order."""
        if upper < lower:
            return []

        values: list[Value] = []
        self._collect_range(self._root, lower, upper, values)
        return values

    def _collect_values(
        self, node: _Node[Key, Value] | None, values: list[Value]
    ) -> None:
        if node is None:
            return

        self._collect_values(node.left, values)
        values.append(node.value)
        self._collect_values(node.right, values)

    def _collect_range(
        self,
        node: _Node[Key, Value] | None,
        lower: Key,
        upper: Key,
        values: list[Value],
    ) -> None:
        if node is None:
            return

        # The key order rules out one entire subtree at either boundary.
        if node.key < lower:
            self._collect_range(node.right, lower, upper, values)
            return
        if upper < node.key:
            self._collect_range(node.left, lower, upper, values)
            return

        self._collect_range(node.left, lower, upper, values)
        values.append(node.value)
        self._collect_range(node.right, lower, upper, values)

    def _insert(
        self, node: _Node[Key, Value] | None, key: Key, value: Value
    ) -> _Node[Key, Value]:
        if node is None:
            return _Node(key, value)
        if key < node.key:
            node.left = self._insert(node.left, key, value)
        elif node.key < key:
            node.right = self._insert(node.right, key, value)
        else:
            node.value = value
            return node
        return self._rebalance(node)

    def _delete(
        self, node: _Node[Key, Value] | None, key: Key
    ) -> tuple[_Node[Key, Value] | None, bool]:
        if node is None:
            return None, False

        if key < node.key:
            node.left, removed = self._delete(node.left, key)
        elif node.key < key:
            node.right, removed = self._delete(node.right, key)
        else:
            if node.left is None:
                return node.right, True
            if node.right is None:
                return node.left, True

            # Use the next key in order when both children must be kept.
            successor = node.right
            while successor.left is not None:
                successor = successor.left
            node.key, node.value = successor.key, successor.value
            node.right, _ = self._delete(node.right, successor.key)
            removed = True

        return self._rebalance(node), removed

    @staticmethod
    def _height(node: _Node[Key, Value] | None) -> int:
        return node.height if node is not None else 0

    def _update_height(self, node: _Node[Key, Value]) -> None:
        node.height = 1 + max(
            self._height(node.left), self._height(node.right)
        )

    def _balance_factor(self, node: _Node[Key, Value]) -> int:
        return self._height(node.left) - self._height(node.right)

    def _rebalance(self, node: _Node[Key, Value]) -> _Node[Key, Value]:
        self._update_height(node)
        balance = self._balance_factor(node)

        if balance > 1:
            left = node.left
            assert left is not None
            if self._balance_factor(left) < 0:
                node.left = self._rotate_left(left)
            return self._rotate_right(node)

        if balance < -1:
            right = node.right
            assert right is not None
            if self._balance_factor(right) > 0:
                node.right = self._rotate_right(right)
            return self._rotate_left(node)

        return node

    def _rotate_left(self, node: _Node[Key, Value]) -> _Node[Key, Value]:
        pivot = node.right
        assert pivot is not None
        node.right = pivot.left
        pivot.left = node
        # The old root is now a child, so its height must be updated first.
        self._update_height(node)
        self._update_height(pivot)
        return pivot

    def _rotate_right(self, node: _Node[Key, Value]) -> _Node[Key, Value]:
        pivot = node.left
        assert pivot is not None
        node.left = pivot.right
        pivot.right = node
        self._update_height(node)
        self._update_height(pivot)
        return pivot
