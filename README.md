# EngInventory

EngInventory is an offline desktop app for lending engineering lab equipment. It tracks equipment, photos, availability, loans, waitlists, and returns. The catalog uses custom data structures for live search and browsing. SQLite keeps the records between sessions.

## Run from source

Use Python 3.11. Run the commands from the repository root.

### With uv

```sh
uv sync --locked
uv run --locked python -m src.main
```

### With Python and pip

Create a virtual environment and install the dependencies from
`requirements.txt`.

**Windows (PowerShell)**

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m src.main
```

**macOS or Linux**

```sh
python3.11 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m src.main
```

The first run asks you to create an Admin account. Admins can register Student and Faculty accounts under **Accounts → Register Borrower**. The running app needs no internet connection.

## Run the presentation demo

```sh
uv run --locked python -m src.main --demo
```

With pip, append `--demo` to the launch command for your platform.

The demo uses a separate `EngInventory-demo` data folder with 30 fictional catalog items, an overdue loan, a Ready reservation, and sample loan history. Edits to the demo persist between runs.

| Role | Login name |
| --- | --- |
| Admin | `demo-admin` |
| Student | `demo-student` |
| Faculty | `demo-faculty` |

All three example accounts use password `EngInventory demo only`. These public credentials are for the demo database only. The production database still uses your own accounts.

## Optional tools

- **Ready for Pickup** shows all uncollected reservations to Admins and each borrower's own reservations to that borrower.
- **Inventory Statistics** shows Admins the ten most-borrowed items and the share of serviceable units currently on loan.
- **Scan Item ID** accepts a numeric ID from a keyboard-mode scanner. Typing, pasting, and Enter work in the same dialog.
- **Storage Route** finds a path from the configured start to the selected item's rack. Add a verified `storage_layout.json` beside the real database. The demo uses a fictional map.
- **Dark Mode** switches the app's appearance for the current session.

## Tests and submission documents

```sh
uv run --locked python -m unittest discover -s tests
```

With pip, run `-m unittest discover -s tests` using the virtual environment's Python shown above. Tests use temporary databases and offscreen Qt.

- [Technical report](docs/enginventory-technical-report.pdf) and [complexity tables](docs/complexity.md)
- [User manual](docs/enginventory-user-manual.pdf)
- [Contribution matrix](docs/contributions.md) and [release evidence checklist](docs/release-evidence.md)

## Windows release status

The source app resolves the Windows data directory through `%LOCALAPPDATA%\EngInventory`. The Windows installer and clean-VM verification are pending. The release checklist documents the files and checks required for the installer.
