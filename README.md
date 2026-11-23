# EngInventory

EngInventory is a solo school project for tracking equipment and tool loans in an engineering lab. The goal is a Windows desktop app that works offline and helps lab staff see what’s available, who borrowed an item, and when it’s due back.

## Project status

Early development. The first milestone is to add one item through the desktop interface, close the app, and confirm the item is still there after reopening.

## Planned features

- Catalog equipment with specifications, a photo, condition, and storage location.
- Browse by category and search by item name or ID.
- Record loans and returns, manage a first-in, first-out waitlist, and flag overdue items.
- Give administrators inventory controls and let borrowers view their own loans.
- Export records to CSV and back up or restore local data.

## Development setup

The project uses Python 3.11 and [uv](https://docs.astral.sh/uv/). SQLite stores data locally, and PySide6 is the planned desktop toolkit.

Once `pyproject.toml` and `uv.lock` are in the repo, run these commands from the project root:

```bash
uv sync --locked
uv run python --version
```

The version check should print `Python 3.11.x`. Once the desktop entry point is available, launch the app with:

```bash
uv run python -m src.main
```

## Data structures and testing

The assignment requires custom data structures and algorithms. Planned uses include a hash table for exact ID lookup, an AVL tree for sorted browsing, a trie for prefix search, and a queue for the waitlist.

Each required DSA module will have at least five unit-test assertions covering normal, boundary, and error cases. App checks will also verify that invalid inputs show a clear error and leave saved records unchanged.

Run the application smoke tests with:

```bash
uv run --locked python -m unittest discover -s tests
```

The tests use temporary databases and run Qt without opening desktop windows.

## Windows release

Development takes place on macOS. The installer will be built and verified on Windows, with an offline launch tested in a clean Windows environment.
