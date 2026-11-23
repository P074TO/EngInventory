"""Generate and reuse thumbnails for saved equipment photos."""

from pathlib import Path

from PySide6 import QtCore, QtGui


def get_thumbnail_path(db_path: Path, image_filename: str) -> Path | None:
    """
    Return a cached thumbnail or create one from the saved photo.

    Return None if photo annot be read or the thumbnail cannot
    be saved. A cache hit is O(1) in image size. Generating a thumbnail
    takes O(b + p) for b encoded bytes and p decoded pixels.
    """
    original_path = db_path.parent / "images" / image_filename
    thumbnail_path = db_path.parent / "thumbnails" / image_filename

    if thumbnail_path.is_file():
        return thumbnail_path

    image = QtGui.QImage(str(original_path))

    if image.isNull():
        return None

    thumbnail = image.scaled(64, 64, QtCore.Qt.AspectRatioMode.KeepAspectRatio)

    try:
        thumbnail_path.parent.mkdir(parents=True, exist_ok=True)
    except OSError:
        return None

    # Publish the cache file only after the full image is written.
    save_path = QtCore.QSaveFile(str(thumbnail_path))
    if save_path.open(QtCore.QIODevice.OpenModeFlag.WriteOnly) is False:
        return None
    image_format = QtCore.QByteArray(
        thumbnail_path.suffix.lstrip(".").encode("ascii")
    )
    writer = QtGui.QImageWriter(save_path, image_format)

    if not writer.write(thumbnail):
        save_path.cancelWriting()
        return None

    if not save_path.commit():
        return None
    else:
        return thumbnail_path
