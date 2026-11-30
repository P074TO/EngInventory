"""First-in, first-out queue for waitlist requests.

Operation                     Worst-case time
enqueue, dequeue              O(1)
front, is_empty               O(1)

Storage is O(n) for n requests. Head and tail pointers let each
operation access the required end directly.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Generic, TypeVar

Value = TypeVar("Value")


@dataclass(slots=True)
class _Node(Generic[Value]):
    value: Value
    next: _Node[Value] | None = None


class Queue(Generic[Value]):
    """Store and serve entries in arrival order."""

    def __init__(self) -> None:
        """Start with an empty queue."""
        self._head: _Node[Value] | None = None
        self._tail: _Node[Value] | None = None

    def enqueue(self, value: Value) -> None:
        """Add a value at the back."""
        node = _Node(value)
        if self._tail is None:
            self._head = node
        else:
            self._tail.next = node
        self._tail = node

    def dequeue(self) -> Value:
        """Remove and return the front value, or raise IndexError if empty."""
        head = self._head
        if head is None:
            raise IndexError("Cannot dequeue from an empty queue.")

        self._head = head.next
        if self._head is None:
            # The next enqueued value must become both the head and tail.
            self._tail = None
        return head.value

    def front(self) -> Value:
        """Read the front value without removing it, or raise if empty."""
        head = self._head
        if head is None:
            raise IndexError("Cannot read the front of an empty queue.")
        return head.value

    def is_empty(self) -> bool:
        """Report whether the queue has any entries."""
        return self._head is None
