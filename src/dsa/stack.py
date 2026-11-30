"""Last-in, first-out stack for completed equipment returns.

Operation                  Worst-case time
push, pop, peek            O(1)
is_empty                   O(1)

The top pointer gives direct access to the most recent entry. Storage
is O(n) for n entries.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Generic, TypeVar

Value = TypeVar("Value")


@dataclass(slots=True)
class _Node(Generic[Value]):
    value: Value
    next: _Node[Value] | None


class Stack(Generic[Value]):
    """Store entries with the most recent one at the top."""

    def __init__(self) -> None:
        """Start with an empty stack."""
        self._top: _Node[Value] | None = None

    def push(self, value: Value) -> None:
        """Put a new entry on top in O(1) time."""
        self._top = _Node(value, self._top)

    def pop(self) -> Value:
        """Remove the top entry in O(1) time, or raise if empty."""
        top = self._top
        if top is None:
            raise IndexError("Cannot pop from an empty stack.")
        self._top = top.next
        return top.value

    def peek(self) -> Value:
        """Read the top entry in O(1) time, or raise if empty."""
        top = self._top
        if top is None:
            raise IndexError("Cannot peek at an empty stack.")
        return top.value

    def is_empty(self) -> bool:
        """Report whether the stack has any entries in O(1) time."""
        return self._top is None
