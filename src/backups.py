"""Back up and restore the local inventory database and its photos."""

import filecmp
import shutil
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4
from zipfile import ZIP_DEFLATED, ZipFile

from .audit import sync_audit_log
from .db import init_db


def _copy_database(source: Path, destination: Path) -> None:
    """Copy a consistent SQLite snapshot using the online backup API."""
    with (
        closing(
            sqlite3.connect(f"{source.resolve().as_uri()}?mode=ro", uri=True)
        ) as original,
        closing(sqlite3.connect(destination)) as copy,
    ):
        original.backup(copy)


def _photo_name(name: str) -> str:
    """Accept only an individual photo filename for portable archives."""
    if (
        not name
        or name in (".", "..")
        or any(character in name for character in ("/", "\\", ":", "\x00"))
    ):
        raise ValueError("The backup contains an invalid photo filename.")
    return name


def _photo_names(db_path: Path) -> set[str]:
    """Read the filenames referenced by the saved catalog."""
    with closing(sqlite3.connect(db_path)) as connection:
        rows = connection.execute(
            "SELECT DISTINCT image_filename FROM items WHERE image_filename IS NOT NULL"
        )
        return {_photo_name(row[0]) for row in rows}


def backup_inventory(db_path: Path, destination: Path) -> None:
    """Write a ZIP snapshot in time proportional to the database and photo bytes."""
    if destination.suffix.lower() != ".zip":
        raise ValueError("Choose a filename ending in .zip.")
    with TemporaryDirectory(dir=destination.parent) as folder:
        stage = Path(folder)
        snapshot = stage / "inventory.db"
        _copy_database(db_path, snapshot)
        with ZipFile(
            stage / "backup.zip", "w", compression=ZIP_DEFLATED
        ) as archive:
            archive.write(snapshot, "inventory.db")
            for name in sorted(_photo_names(snapshot)):
                image = db_path.parent / "images" / name
                if image.is_symlink() or not image.is_file():
                    raise ValueError(
                        f"Could not back up the saved photo {name}."
                    )
                archive.write(image, f"images/{name}")
        (stage / "backup.zip").replace(destination)


def restore_inventory(db_path: Path, backup: Path) -> None:
    """Restore the database and its referenced photos from a validated ZIP.

    Read and copy data in time proportional to the database and photo bytes.
    Use staging space for a copy of the archive contents.
    """
    with TemporaryDirectory(dir=db_path.parent) as folder:
        stage = Path(folder)
        snapshot = stage / "inventory.db"
        staged_images = stage / "images"
        staged_images.mkdir()
        with ZipFile(backup) as archive:
            entries = {
                entry.filename.casefold(): entry
                for entry in archive.infolist()
            }
            if (
                len(entries) != len(archive.infolist())
                or "inventory.db" not in archive.namelist()
            ):
                raise ValueError(
                    "The backup has missing or duplicate entries."
                )
            for entry in entries.values():
                name = entry.filename
                if name == "inventory.db":
                    destination = snapshot
                elif name.startswith("images/"):
                    destination = staged_images / _photo_name(name[7:])
                else:
                    raise ValueError(
                        "The backup contains an unexpected entry."
                    )
                with (
                    archive.open(entry) as source,
                    destination.open("xb") as target,
                ):
                    shutil.copyfileobj(source, target)

        with closing(sqlite3.connect(snapshot)) as connection:
            if connection.execute("PRAGMA quick_check").fetchall() != [
                ("ok",)
            ]:
                raise ValueError(
                    "The backup database failed its integrity check."
                )
        names = _photo_names(snapshot)
        if names != {path.name for path in staged_images.iterdir()}:
            raise ValueError("The backup does not match its catalog photos.")
        init_db(snapshot)
        with (
            closing(sqlite3.connect(snapshot)) as restored,
            closing(sqlite3.connect(db_path)) as current,
        ):
            for table in ("items", "loans", "waitlist_requests", "accounts"):
                query = f"PRAGMA table_info({table})"
                required = {row[1] for row in current.execute(query)}
                present = {row[1] for row in restored.execute(query)}
                if not required <= present:
                    raise ValueError(
                        "The backup database has an incompatible schema."
                    )
            if (
                restored.execute("PRAGMA foreign_key_check").fetchone()
                is not None
            ):
                raise ValueError(
                    "The backup database contains broken record links."
                )

        images = db_path.parent / "images"
        images.mkdir(exist_ok=True)
        installed: list[Path] = []
        try:
            # Leave current photo paths intact until SQLite commits the restore.
            with closing(sqlite3.connect(snapshot)) as connection:
                for name in names:
                    image = images / name
                    source = staged_images / name
                    if (
                        image.is_file()
                        and not image.is_symlink()
                        and filecmp.cmp(source, image, shallow=False)
                    ):
                        continue
                    while image.exists() or image.is_symlink():
                        item_prefix = name.split("_", 1)[0]
                        image = (
                            images
                            / f"{item_prefix}_{uuid4().hex[:8]}{Path(name).suffix}"
                        )
                    if image.name != name:
                        connection.execute(
                            "UPDATE items SET image_filename = ? WHERE image_filename = ?",
                            (image.name, name),
                        )
                    source.rename(image)
                    installed.append(image)
                connection.commit()
            _copy_database(snapshot, db_path)
        except Exception:
            for image in installed:
                image.unlink(missing_ok=True)
            raise

    sync_audit_log(db_path)
