"""Stable merge sort for report rows.

Operation                 Worst-case cost for n rows
Sort                      O(n log n) time
Auxiliary storage         O(n) space

The key function runs once for each row. The time bound assumes
constant-time key extraction and comparison. The recursion uses a
stack of depth O(log n).
"""

from collections.abc import Callable, Iterable
from typing import Protocol, Self, TypeVar


class _OrderedKey(Protocol):
    """Support comparisons with other keys of the same type."""

    def __lt__(self, other: Self, /) -> bool: ...


Key = TypeVar("Key", bound=_OrderedKey)
Value = TypeVar("Value")


def merge_sort(
    values: Iterable[Value], *, key: Callable[[Value], Key]
) -> list[Value]:
    """Return a new list in ascending key order in O(n log n) time.

    Rows with equal keys stay in their original relative order.
    """
    entries = [(key(value), value) for value in values]
    return [value for _, value in _sort_entries(entries)]


def _sort_entries(
    entries: list[tuple[Key, Value]],
) -> list[tuple[Key, Value]]:
    """Recursively sort each half, then merge their cached keys."""
    if len(entries) < 2:
        return entries

    midpoint = len(entries) // 2
    left = _sort_entries(entries[:midpoint])
    right = _sort_entries(entries[midpoint:])
    merged: list[tuple[Key, Value]] = []
    left_index = right_index = 0

    while left_index < len(left) and right_index < len(right):
        if right[right_index][0] < left[left_index][0]:
            merged.append(right[right_index])
            right_index += 1
        else:
            # A tie takes the earlier row from the left half first.
            merged.append(left[left_index])
            left_index += 1

    merged.extend(left[left_index:])
    merged.extend(right[right_index:])
    return merged
