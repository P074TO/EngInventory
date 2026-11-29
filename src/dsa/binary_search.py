"""Binary search on sorted sequences.

Operation                       Time for n values
lower_bound, binary_search      O(log n)
Auxiliary space                 O(1)

These costs assume constant-time indexing, key extraction, and key
comparison. The supplied sequence must be sorted in ascending key order.
"""

from collections.abc import Callable, Sequence
from typing import Protocol, Self, TypeVar


class _OrderedKey(Protocol):
    """Support comparisons with other keys of the same type."""

    def __lt__(self, other: Self, /) -> bool: ...


Key = TypeVar("Key", bound=_OrderedKey)
Value = TypeVar("Value")


def lower_bound(
    values: Sequence[Value], target: Key, *, key: Callable[[Value], Key]
) -> int:
    """Find the first key at or above the target in O(log n) time.

    Return the sequence length if all keys are smaller than the target.
    """
    low = 0
    high = len(values)
    while low < high:
        middle = (low + high) // 2
        if key(values[middle]) < target:
            low = middle + 1
        else:
            # Keep this key as a candidate and search earlier positions.
            high = middle
    return low


def binary_search(
    values: Sequence[Value], target: Key, *, key: Callable[[Value], Key]
) -> int | None:
    """Return the first exact match in O(log n) time, or None if absent."""
    index = lower_bound(values, target, key=key)
    # A lower bound can point to a larger key when the target is missing.
    if index == len(values) or target < key(values[index]):
        return None
    return index
