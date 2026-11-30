"""Singly linked list for active-loan records.

Operation                     Worst-case time
insert at tail                O(1)
remove by key                 O(n)
traverse all entries          O(n)

Storage is O(n) for n entries. Traversal uses O(1) extra space when
consumed one value at a time.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Generic, TypeVar

Value = TypeVar("Value")


@dataclass(slots=True)
class _Node(Generic[Value]):
    key: int
    value: Value
    next: _Node[Value] | None = None


class LinkedList(Generic[Value]):
    """Store values in insertion order with integer keys for removal."""

    def __init__(self) -> None:
        """Start with an empty list."""
        self._head: _Node[Value] | None = None
        self._tail: _Node[Value] | None = None

    def insert(self, key: int, value: Value) -> None:
        """Append an entry to the tail."""
        node = _Node(key, value)
        if self._tail is None:
            self._head = node
        else:
            self._tail.next = node
        self._tail = node

    def remove(self, key: int) -> bool:
        """Remove the first matching key and report whether it existed."""
        previous: _Node[Value] | None = None
        node = self._head
        while node is not None and node.key != key:
            previous, node = node, node.next

        if node is None:
            return False

        if previous is None:
            self._head = node.next
        else:
            previous.next = node.next

        # Removing the only entry clears the tail as well as the head.
        if node is self._tail:
            self._tail = previous

        return True

    def traverse(self) -> Iterator[Value]:
        """Yield values from head to tail in insertion order."""
        node = self._head
        while node is not None:
            yield node.value
            node = node.next
