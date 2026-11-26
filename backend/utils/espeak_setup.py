"""Make espeak-ng find its data directory, whatever the install path looks like.

espeak-ng stores the data path in a fixed-size buffer and silently falls back
to the path baked in at build time when the configured one does not fit.
The fallback directory does not exist on a normal machine, so the library
prints ``Error processing file .../phontab`` and aborts the whole process --
which takes the whole Voicebox backend down with it.

The stock ``espeakng_loader`` package puts the data directory next to the
library, so the path grows with the install prefix: a deep virtualenv or a
PyInstaller bundle easily pushes it past the limit.  We therefore stage the
data under a short path of our own and point espeak-ng at that.
"""

import logging
import os
import shutil
import tempfile
from pathlib import Path

logger = logging.getLogger(__name__)

# espeak-ng appends "espeak-ng-data" to whatever path it is given, so the
# path we pass must be the *parent* of the data directory.
_DATA_DIR_NAME = "espeak-ng-data"

# espeak-ng keeps the path in a fixed-size buffer.  Measured on this machine:
# a path of 142 characters still works, 154 characters does not -- past the
# limit espeak-ng silently falls back to the path baked in at build time and
# then aborts the process.  Stay far below that and always stage the data
# under a short path.
_MAX_PATH_LENGTH = 64

_staged_root: Path | None = None


def _package_data_dir() -> Path | None:
    """Return the espeak-ng data directory shipped by espeakng_loader."""
    try:
        import espeakng_loader
    except ImportError:
        return None

    try:
        return Path(espeakng_loader.get_data_path())
    except Exception:  # pragma: no cover - the package always ships the data
        return None


def _stage_data_dir(data_dir: Path) -> Path | None:
    """Expose *data_dir* under a short parent directory.

    Returns the parent to hand to espeak-ng, or None when the data could not
    be staged (the caller then leaves espeak-ng alone).
    """
    parent = data_dir.parent
    if len(str(parent)) <= _MAX_PATH_LENGTH and parent.is_dir():
        # Already short enough -- use it as-is.
        return parent

    root = Path(tempfile.gettempdir()) / "voicebox-espeak"
    staged = root / _DATA_DIR_NAME
    try:
        root.mkdir(parents=True, exist_ok=True)
        if staged.is_symlink() or staged.exists():
            # Already staged (or a leftover real directory) -- refresh it.
            if staged.is_symlink() or staged.is_file():
                staged.unlink()
            elif staged.is_dir():
                shutil.rmtree(staged)
        try:
            os.symlink(data_dir, staged, target_is_directory=True)
        except OSError:
            # Windows refuses symlinks without elevated rights -- copy the
            # ~4 MB of data instead.
            shutil.copytree(data_dir, staged)
    except OSError as exc:
        logger.warning("Could not stage the espeak-ng data directory: %s", exc)
        return None

    if not staged.is_dir():
        return None
    return root


def ensure_espeak_data_path() -> str | None:
    """Point phonemizer at a usable espeak-ng data directory.

    Safe to call more than once; only the first call does any work.

    Returns:
        The directory that was configured, or None when nothing was changed.
    """
    global _staged_root

    data_dir = _package_data_dir()
    if data_dir is None:
        return None

    parent = _stage_data_dir(data_dir)
    if parent is None:
        return None

    try:
        from phonemizer.backend.espeak.wrapper import EspeakWrapper
    except ImportError:  # pragma: no cover - phonemizer ships with misaki
        return None

    try:
        EspeakWrapper.set_data_path(str(parent))
    except Exception as exc:  # pragma: no cover - defensive
        logger.warning("Could not configure the espeak-ng data path: %s", exc)
        return None

    _staged_root = parent
    logger.info("espeak-ng data path set to %s", parent)
    return str(parent)
