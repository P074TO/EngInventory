"""Binary min-heap for prioritizing overdue loans.

Operation                  Time for n entries
insert, extract_min        O(log n) amortized
heapify                    O(n)
is_empty                   O(1)

These costs assume constant-time key comparisons. Sifting changes at
most one path, and occasional backing-list resizes affect single
operations. The heap stores O(n) entries.
"""

from collections.abc import Iterable
from typing import Generic, Protocol, Self, TypeVar


class _OrderedKey(Protocol):
    """Support comparison with other keys of the same type."""

    def __lt__(self, other: Self, /) -> bool: ...


Key = TypeVar("Key", bound=_OrderedKey)
Value = TypeVar("Value")


class MinHeap(Generic[Key, Value]):
    """Keep the entry with the smallest key at the root."""

    def __init__(self) -> None:
        """Start with an empty heap."""
        self._entries: list[tuple[Key, Value]] = []

    def insert(self, key: Key, value: Value) -> None:
        """Add one entry and restore the heap order in O(log n) sift time."""
        entries = self._entries
        entries.append((key, value))
        index = len(entries) - 1
        while index > 0:
            parent = (index - 1) // 2
            if not entries[index][0] < entries[parent][0]:
                break
            entries[index], entries[parent] = entries[parent], entries[index]
            index = parent

    def extract_min(self) -> Value:
        """Remove the value with the smallest key, or raise if empty."""
        if self.is_empty():
            raise IndexError("Cannot extract from an empty heap.")

        entries = self._entries
        _, minimum = entries[0]
        last = entries.pop()
        if entries:
            entries[0] = last
            self._sift_down(0)
        return minimum

    def heapify(self, entries: Iterable[tuple[Key, Value]]) -> None:
        """Replace the heap with entries and arrange them in O(n) time."""
        self._entries = list(entries)
        # Leaves already satisfy heap order. Fix parents from the bottom up.
        for index in range(len(self._entries) // 2 - 1, -1, -1):
            self._sift_down(index)

    def is_empty(self) -> bool:
        """Report whether the heap has no entries in O(1) time."""
        return not self._entries

    def _sift_down(self, index: int) -> None:
        """Move an entry down until its key is no larger than its children."""
        entries = self._entries
        size = len(entries)
        child = 2 * index + 1
        while child < size:
            right = child + 1
            if right < size and entries[right][0] < entries[child][0]:
                child = right
            if not entries[child][0] < entries[index][0]:
                break
            entries[index], entries[child] = entries[child], entries[index]
            index = child
            child = 2 * index + 1
