# EngInventory technical report

**Jr Rob Saluday | November 26, 2026 (Philippine time)**

## An offline equipment lending desk

EngInventory models the engineering lab as a local lending desk. Lab staff add equipment, attach photos, and account for the condition of each unit. Students and faculty search the catalog, request a loan or a waitlist spot, and see their own records. PySide6 provides the desktop interface. SQLite stores transactions across sessions, while custom in-memory structures handle catalog queries and the ordering operations covered by the assignment.

The central engineering problem is reconciling **availability** with **physical stock**. Three acquired units can correspond to an open loan, a unit reserved for pickup, and a damaged unit. The stock query combines these facts for the table, the item details pane, and the borrowing rule. Condition rows share an Item ID, so a physical change in stock remains tied to the catalog record and its history.

This report explains the architecture, maps all nine required data structures and algorithms to operations, and reports measurements from a generated 5,000-item dataset. It also covers five bonus features and records the outstanding Windows verification. The separate 30-item demo is intended for narration and live operation. It supplies fixture accounts for all three roles.

| Section | Subject |
| --- | --- |
| 02–03 | Architecture, data model, and lending transactions |
| 04–05 | Search, DSA mapping, and complexity |
| 06–07 | Optional tools, testing, and measured results |
| 08–09 | Release status and visualization references |

## Scope of verification

The source app, tests, screenshots, and benchmarks were exercised on Apple Silicon macOS. Windows installation and physical scanner checks are tracked separately. I worked on EngInventory solo with assistance from Codex. Assigned commit timestamps and actual evidence dates are recorded separately.

<!-- page -->

# 02 · Architecture and persistence

The UI renders one catalog and a details pane. Its handlers call storage functions for borrowing, returning, exporting, and restoring. After a successful write, the UI reloads the relevant records from SQLite and refreshes its in-memory indexes. The next read sees the committed data. A restart reconstructs the same searchable catalog from storage.

<!-- architecture -->

## Where each kind of data lives

| Location | Responsibility |
| --- | --- |
| SQLite | Items and serial uniqueness, accounts, loans, waitlist requests, and the audit ledger. |
| Local image folders | Original copied JPG/PNG images and generated thumbnails. The item stores the filename. |
| In-memory indexes | Exact ID and serial lookup, A–Z and category ordering, name prefix suggestions, and the session’s active loan list. |
| Local files | CSV exports, the audit log of committed events, and a separate search timing log. |

The app acquires a Qt file lock in the active data folder before initialization and keeps it until exit. The signed-out shell shows the catalog headers and an empty details pane. SQLite owns durable state. Cached search and display data are regenerated from database reads as the session changes.

Catalog photo files receive the item ID and a short random suffix. The app recreates a missing thumbnail from its original image. The backup action snapshots SQLite and the referenced originals. Restore validates the archive and database, then stages photos before applying the snapshot. The app asks for a fresh sign-in after restoring account state. The lab map is a separate deployment file.

<!-- page -->

# 03 · Borrow, return, and waitlist

## Borrow one unit

A borrower session supplies an account identity. The loan transaction resolves the account’s school ID, name, and role from storage. It verifies the equipment record, derives current availability, and inserts the loan if stock is available. Starting the SQLite write transaction before reading stock protects the last unit from competing writes. The app records the audit event in that transaction and refreshes the catalog after commit.

> Borrow: resolve identity → lock and read stock → require one available unit → insert loan and audit event → commit → refresh view.

## Return or reserve

A return records a timestamp and condition on the active loan. **Good** can release the unit. If someone is waiting, the app rebuilds the item’s custom FIFO queue in request ID order and promotes its first entry. That Ready reservation links back to the return and holds one unit in the same transaction. **Damaged** and **Lost** close the loan and keep the unit out of lendable stock. Pickup checks the borrower identity, creates the new loan, and marks the hold collected atomically.

Undo keeps one candidate in a custom stack for the current Admin session. The reversal can reopen a loan and undo an uncollected hold. If the hold was picked up or no unit can be taken back, the operation is blocked and persisted state remains consistent. Existing unlinked records remain available to Admin. Student and Faculty sessions read and act on their own linked records.

## Detect overdue equipment

The heap orders candidates by due date and then loan ID. The app selects open loans with a due date before today in Philippine time, heapifies them, and extracts the minimum until empty. The loan ID makes ties deterministic. The earliest deadline appears first, and loans due today stay outside the alert.

> Overdue: choose Philippine date → select open loans with earlier due dates → heapify candidates → extract the earliest deadline repeatedly.

<!-- page -->

# 04 · Catalog and report algorithms

## Search and browsing

The catalog stores exact Item IDs and serials in separate custom hash tables. Collision chains keep exact keys addressable even when they map to the same bucket. The name and category indexes use AVL trees. In-order traversal produces the A–Z catalog. Category filtering bounds the query to one category so the tree can skip unrelated subtrees.

The trie stores names as character paths with item IDs at matching terminals. A shared starting string such as “Digital” leads to a subtree of suggestions and results. Duplicate names retain all their IDs. The general search field combines exact ID or serial matches with prefix matches. The scan dialog uses the exact Item ID index alone, so another item with the same text as its serial cannot be selected accidentally.

A backend lookup takes expected constant time for a fixed-length exact key. A broad prefix can visit many trie nodes and produce many item rows, plus condition rows and photos. The benchmark measures screen updates separately from the kernel-only comparison of lookup methods.

## Reports

Inventory CSV uses stable merge sort to order item names. Loan history is sorted by borrowing time and a deterministic tie key. The date filter converts the chosen Philippine dates into UTC limits. It uses two binary lower bounds on sorted records to find an inclusive local-day window. Report export still sorts and writes rows. Binary search speeds up boundary selection within that work.

| Decision | Trade-off |
| --- | --- |
| Separate exact, ordered, and prefix indexes | Faster common reads with extra memory and rebuild work. |
| Stable merge sort | Predictable ordering of ties with O(n) working memory. |
| FIFO for fair allocation | Constant-time operations at the ends. Rebuilding still depends on the number of reservations. |

<!-- page -->

# 05 · Complexity and DSA mapping

| Structure | App operation | Core time | Space |
| --- | --- | --- | --- |
| Hash table | Item ID and serial lookup | Expected O(1) get/delete/contains and amortized insert. Worst case O(n). | O(n + c), with c buckets. |
| AVL tree | A–Z listing and category range | Insert/delete O(log n), rotation O(1), traverse O(n), range O(log n + k). | O(n), plus O(log n) traversal stack and results. |
| Trie | Name prefix search | Insert/remove O(Lb + d), prefix O(Pb + s + k). | O(t + n) for nodes and item IDs. |
| Queue | Fair per-item waitlist | Enqueue/dequeue/front O(1). | O(n) nodes. |
| Stack | Latest return reversal | Push/pop/peek O(1). | O(n) nodes. The UI keeps one candidate. |
| Binary min-heap | Prioritize overdue loans | Heapify O(n), insert/extract-min O(log n) amortized. | O(n) entries. |
| Linked list | Session active-loan records | Append O(1), remove and traverse O(n). | O(n) nodes. |
| Merge sort | Stable report sorting | O(n log n). | O(n) auxiliary. |
| Binary search | Report date limits | O(log n), exact and lower bound. | O(1) auxiliary. |
| BFS (bonus) | Route by walkable connections | O(V + E). | O(V) auxiliary and O(V + E) graph. |

Here n denotes entries. In an AVL range query, k counts returned matches. For the trie, L is name length, P is prefix length, b bounds a node’s children, d counts duplicates of one name, s counts matching subtree nodes, and k counts returned IDs. V and E count graph waypoints and walkable links.

The comparison-based bounds assume constant-time key comparisons. Hashing a string adds work proportional to its length. SQLite queries, thumbnail decoding, and drawing results are separate from these in-memory bounds. The app rebuilds its ordered indexes after a committed mutation.

<!-- page -->

# 06 · Optional tools and presentation data

Ready for Pickup shows all uncollected reservations to Admins and each borrower’s own reservations to that account. It reads the persisted markers created by FIFO promotion in the Return flow. The board survives an app restart and shows the same Ready state as the item details pane.

Inventory Statistics ranks the ten most borrowed items by lifetime loan count. Utilization means **units currently on loan divided by serviceable units**. Serviceable stock excludes damaged and lost units. A Ready hold affects availability and remains distinct from an active loan. With no serviceable units, utilization is unavailable.

Scan Item ID accepts keyboard-mode input, typing, or paste. The label carries a numeric Item ID, and Enter submits the form. The dialog stays open when the identifier is invalid or missing. Qt key events verified the app-side flow. Physical scanner acceptance still needs a device and instructor confirmation.

Storage Route uses BFS with the custom queue to find the fewest walkable connections from a configured start. Shelves reached from the same spot share an access waypoint and retain their specific shelf labels. The sample graph is fictional. Deploying it requires checking real aisle connections, restrictions, and rack labels and supplying the verified JSON graph.

| Demo feature | Example |
| --- | --- |
| Ready hold | Item 1, Digital Multimeter, reserved for Demo Student. |
| Overdue alert | Item 2, Oscilloscope, due two days before seed creation. |
| Statistics | Bench Power Supply has two returned loan records. |
| Scan and route | Scan item 1 and route to Rack A access. |
| Dark mode | Toggle the slate palette and restore the desktop appearance. |

<!-- page -->

# 07 · Testing and measured performance

The final automated run passed **131 tests**. Cases cover collisions, AVL rotations, duplicate trie names, stable sort ties, role ownership, FIFO promotion, return reversal, backups, photos, scanner validation, and route mapping. A separate offscreen Qt walk-through signed in to the seeded database and exercised all five optional tools.

On November 26, 2026, the benchmark ran on ARM64 macOS 27.0.1 with Python 3.11.18 and Qt 6.12.0. The catalog had **5,000 generated items**. Visible sign-in appeared after **214.3 ms**. Admin credential submission through a visible 5,000-row catalog took **217.9 ms**.

| App operation | Rows | Median | Maximum |
| --- | --- | --- | --- |
| Exact Item ID | 1 | 0.43 ms | 0.87 ms |
| Exact serial number | 1 | 0.42 ms | 0.52 ms |
| Focused name prefix | 100 | 2.58 ms | 2.68 ms |
| Broad name prefix | 2,101 | 18.56 ms | 24.65 ms |
| Clear search | 5,000 | 31.52 ms | 39.58 ms |

Seven repeats per query measured setting the search field through queued paints. On the same 300 seeded IDs, kernel-only median times were **14.271 µs** for a linear scan, **0.917 µs** for custom binary search, and **0.250 µs** for custom hash lookup. This comparison excluded index construction. The application logs catalog size, visible row count, and synchronous filtering duration separately from queued paints.

The forced-close harness killed a disposable process with an open SQLite write. SQLite retained all 5,000 committed records, rolled back the pending edit, and passed its integrity check. The actual application entry point reopened after the abandoned lock recovered. The repository includes the verification transcript.

<!-- page -->

# 08 · Release checklist and trade-offs

## Windows deployment

The source app resolves the Windows Local AppData folder for its SQLite database, images, thumbnails, backups, and logs. The brief requires Program Files for the executable and a Start Menu shortcut. The Windows release needs a PyInstaller folder build and a versioned Inno Setup installer. Bundle the SQL schema and both demo assets. Verify installation on a clean Windows VM without development tools, then exercise normal operation offline.

| Verification | Status |
| --- | --- |
| Source app and automated tests | Passed on macOS ARM64. |
| Generated 5,000-item timing and recovery | Passed on macOS with offscreen Qt. |
| Windows build, installer, and clean-VM startup | Pending. |
| Physical scanner on presentation machine | Pending. App-side keyboard input exercised. |
| Storage map for the real lab | Pending onsite review. Sample graph exercised. |

## Design trade-offs

SQLite serializes mutations involving stock and keeps data across restarts. Rebuilding indexes after changes is straightforward to verify and requires extra CPU and memory. Showing condition rows and thumbnails adds work proportional to what the catalog displays. The benchmark measures narrow and broad results to make that distinction visible.

Photo files and database rows use different storage layers. The application cleans up after a failed copy and removes unused photos and thumbnails on deletion. It blocks deletion of an item with loan or waitlist history to preserve those relationships. The backup includes referenced originals. The app can regenerate thumbnails.

For the presentation, show the app’s own exact lookup, AVL rotation, FIFO promotion, overdue ordering, and measured performance. Use the live demo to show an actual equipment photo and a complete lending cycle.

<!-- page -->

# 09 · Visualization references

These interactive references illustrate the algorithms discussed in this report and support presentation preparation. The repository and the tests describe EngInventory’s actual implementation. Use original app footage and diagrams in the graded recording.

| Reference | Suggested review |
| --- | --- |
| [VisuAlgo · Hash table](https://visualgo.net/en/hashtable) | Select separate chaining and insert two colliding keys. Find each key in its bucket. |
| [VisuAlgo · AVL tree](https://visualgo.net/en/bst) | Insert 30, 20, and 10 into an empty AVL tree and trace the rotation. |
| [David Galles, USF · Trie](https://www.cs.usfca.edu/~galles/visualization/Trie.html) | Add words with a common prefix and identify the shared path. |
| [VisuAlgo · Linked list, stack, and queue](https://visualgo.net/en/list) | Compare a linked-list append, FIFO dequeue, and LIFO pop. |
| [VisuAlgo · Binary heap](https://visualgo.net/en/heap) | Watch the max-heap sift and reverse the priority comparison to explain the app’s min-heap. |
| [VisuAlgo · Sorting](https://visualgo.net/en/sorting) | Select Merge and trace the merge of two ordered sublists. |
| [David Galles, USF · Binary and linear search](https://www.cs.usfca.edu/~galles/visualization/Search.html) | Use the same target for both methods and compare the inspected slots. |
| [VisuAlgo · BFS](https://visualgo.net/en/dfsbfs) | Draw a floor-plan graph and watch vertices visited in order of distance in connections. |

VisuAlgo is an educational visualization project led by Steven Halim at the National University of Singapore. The trie and search demonstrations are from David Galles, Department of Computer Science, University of San Francisco. The links were checked November 26, 2026. The report’s architecture figure is original to this submission.
