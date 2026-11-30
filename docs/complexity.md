# Data structure complexity and application mapping

| Structure | Operation and time | Space | EngInventory use |
| --- | --- | --- | --- |
| Hash table | Insert expected amortized O(1). Get, contains, and delete expected O(1). A collision chain can take O(n). | O(n + c) for n entries and c buckets. | Exact Item ID and serial lookup. |
| AVL tree | Insert and delete O(log n). Rotation O(1). In-order traversal O(n). Range query O(log n + k). | O(n), plus O(log n) traversal stack and returned matches. | A–Z inventory and category selection. |
| Trie | Insert and remove O(Lb + d). Prefix search O(Pb + s + k). | O(t + n) for t nodes and n item IDs. | Case-insensitive name suggestions and filtering. |
| Queue | Enqueue, dequeue, front, and empty check O(1). | O(n). | FIFO waitlist and optional BFS frontier. |
| Stack | Push, pop, peek, and empty check O(1). | O(n). The app keeps one undo candidate. | Undo the last Admin return in the current session. |
| Binary min-heap | Insert and extract-min O(log n) amortized. Heapify O(n). | O(n). | Overdue loans with earliest due date first. |
| Linked list | Tail insertion O(1). Remove by key and full traversal O(n). | O(n). Streaming traversal adds O(1). | Active loans in due-date order. |
| Merge sort | Stable ordering O(n log n), with one key extraction per row. | O(n), including working space. | Inventory CSV and ordered loan-history CSV. |
| Binary search | Exact lookup and lower bound O(log n). | O(1) auxiliary space. | Inclusive date window for the already sorted loan history. |
| BFS (optional) | Route traversal O(V + E) for V waypoints and E walkable links. | O(V) auxiliary space. Graph storage O(V + E). | Fewest aisle connections from the counter to the rack. |

The hash bounds assume fixed-length keys. Hashing a serial of length L takes O(L). The AVL, heap, merge sort, and binary search time bounds assume constant-time key comparisons. In the trie row, L is name length, P is prefix length, b bounds the children of one node, d counts duplicate names, s counts matching subtree nodes, and k counts returned matches.

Index lookup and screen rendering have different costs. Even with an expected O(1) exact lookup, a prefix response displaying k rows takes at least O(k) work. The app rebuilds AVL indexes after a committed data mutation. See the report and source docstrings for operation assumptions.
