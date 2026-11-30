"""Hash table with separate chaining for exact item lookups.

Complexity for fixed-length keys and n entries:

Operation                   Expected          Worst case
insert                      O(1) amortized    O(n)
get, contains, delete       O(1)              O(n)
space                       O(n + c), with c allocated buckets

Hashing a serial number takes O(k) time for k characters. Buckets grow
when the load would exceed 75% and keep their capacity after deletions.
"""

from typing import Generic, TypeVar

Key = TypeVar("Key", bound=int | str)
Value = TypeVar("Value")


class HashTable(Generic[Key, Value]):
    """Store values by integer item ID or string serial number."""

    def __init__(self, initial_capacity: int = 8) -> None:
        """Allocate a positive number of empty buckets."""
        if type(initial_capacity) is not int or initial_capacity < 1:
            raise ValueError("Initial capacity must be a positive integer.")

        self._buckets: list[list[tuple[Key, Value]]] = [
            [] for _ in range(initial_capacity)
        ]
        self._size = 0

    def insert(self, key: Key, value: Value) -> None:
        """Store a value, replacing any previous value for the same key."""
        bucket, index = self._locate(key)
        if index is not None:
            bucket[index] = (key, value)
            return

        bucket.append((key, value))
        self._size += 1
        if self._size * 4 > len(self._buckets) * 3:
            self._grow()

    def get(self, key: Key) -> Value | None:
        """Return the stored value, or None if the key is absent."""
        bucket, index = self._locate(key)
        return bucket[index][1] if index is not None else None

    def delete(self, key: Key) -> bool:
        """Remove the key and report whether it was present."""
        bucket, index = self._locate(key)
        if index is None:
            return False

        del bucket[index]
        self._size -= 1
        return True

    def contains(self, key: Key) -> bool:
        """Report whether the key is present."""
        _, index = self._locate(key)
        return index is not None

    def _locate(self, key: Key) -> tuple[list[tuple[Key, Value]], int | None]:
        bucket = self._bucket_for(key)
        for index, (stored_key, _) in enumerate(bucket):
            if stored_key == key:
                return bucket, index
        return bucket, None

    def _bucket_for(self, key: Key) -> list[tuple[Key, Value]]:
        return self._buckets[self._hash_key(key) % len(self._buckets)]

    @staticmethod
    def _hash_key(key: Key) -> int:
        if isinstance(key, int):
            return key

        code = 0
        for character in key:
            # Keep the polynomial hash bounded as the serial grows.
            code = (31 * code + ord(character)) & 0xFFFFFFFF
        return code

    def _grow(self) -> None:
        old_buckets = self._buckets
        self._buckets = [[] for _ in range(2 * len(old_buckets))]

        # Changing the bucket count changes the index for existing entries.
        for bucket in old_buckets:
            for key, value in bucket:
                self._bucket_for(key).append((key, value))
