"""Find and remove the leftovers that pile up on the disk.

Three kinds of rubbish are worth reclaiming:

- **Model downloads that never finished.**  Listenar writes a ``downloading-``
  marker into the model cache before a download starts and only replaces it
  with a verified record once the weights are in place.  A cache folder that
  still carries the marker holds half a model that no engine can load.
- **Blobs nothing points at.**  HuggingFace keeps the real file in ``blobs/``
  and links to it from ``snapshots/``.  A blob no snapshot links to is left
  over from a revision that was replaced, or from a download that died.
- **The folders a frozen build unpacks into the temp directory.**  Each one
  holds over a gigabyte, and a build that was killed never takes it with it.

The app's own cache folder holds voice prompts and combined samples; both are
rebuilt from the voice profiles, so they count as rubbish too.
"""

import logging
import os
import shutil
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

from .. import config
from ..utils.download_state import has_incomplete_download, has_verified_download

logger = logging.getLogger(__name__)

CATEGORY_INCOMPLETE_MODEL = "incomplete_model"
CATEGORY_ORPHAN_BLOB = "orphan_blob"
CATEGORY_APP_TEMP = "app_temp"
CATEGORY_APP_CACHE = "app_cache"

# A frozen build that is running right now unpacks into a folder it touches
# continuously, so one that was written to moments ago belongs to a live
# instance and must be left alone.
LIVE_TEMP_DIR_AGE_SECONDS = 300

# The name HuggingFace gives a cached repo, with the separators swapped out.
REPO_DIR_PREFIX = "models--"

# The entry points a frozen build of this app carries, which is what tells its
# unpacked temp folder apart from another PyInstaller application's.
OUR_BUILD_MARKERS = ("listenar-server", "listenar-mcp")


@dataclass
class CacheEntry:
    """One pile of files that can be reclaimed."""

    category: str
    name: str
    paths: list[Path] = field(default_factory=list)
    size_bytes: int = 0


def _hf_cache_dir() -> Path:
    """The folder HuggingFace keeps its downloads in."""
    from huggingface_hub import constants as hf_constants

    return Path(hf_constants.HF_HUB_CACHE)


def _file_size(path: Path) -> int:
    """The size of a file, or zero when it cannot be read."""
    try:
        return path.stat().st_size
    except OSError:
        return 0


def _dir_size_and_newest(path: Path) -> tuple[int, float]:
    """The total size of the real files under a folder and when they were last written.

    Snapshots hold symbolic links into ``blobs/``; counting them here would
    count the same weights twice.
    """
    total = 0
    newest = 0.0
    try:
        entries = list(path.rglob("*"))
    except OSError:
        return 0, 0.0
    for entry in entries:
        if entry.is_symlink():
            continue
        try:
            if not entry.is_file():
                continue
            stat = entry.stat()
        except OSError:
            continue
        total += stat.st_size
        newest = max(newest, stat.st_mtime)
    return total, newest


def _active_repos() -> set[str]:
    """The repositories whose download is still in flight."""
    from ..backends import get_model_config
    from ..utils.tasks import get_task_manager

    repos: set[str] = set()
    for task in get_task_manager().get_pending_downloads():
        model_config = get_model_config(task.model_name)
        if model_config:
            repos.add(model_config.hf_repo_id)
    return repos


def _repo_id(repo_dir: Path) -> str:
    """The HuggingFace repo id a cache folder belongs to."""
    return repo_dir.name[len(REPO_DIR_PREFIX) :].replace("--", "/")


def _repo_is_abandoned(repo_dir: Path) -> bool:
    """Whether a model download started and never finished."""
    return has_incomplete_download(repo_dir)


def _referenced_blobs(repo_dir: Path) -> set[str]:
    """The blob names the repo's snapshots point at."""
    referenced: set[str] = set()
    snapshots = repo_dir / "snapshots"
    if not snapshots.is_dir():
        return referenced
    try:
        entries = list(snapshots.rglob("*"))
    except OSError:
        return referenced
    for entry in entries:
        if not entry.is_symlink():
            continue
        try:
            referenced.add(Path(os.readlink(entry)).name)
        except OSError:
            continue
    return referenced


def _scan_model_cache() -> list[CacheEntry]:
    """The model files that are of no use to anyone."""
    entries: list[CacheEntry] = []
    hub = _hf_cache_dir()
    if not hub.is_dir():
        return entries

    active = _active_repos()
    for repo_dir in sorted(hub.glob(f"{REPO_DIR_PREFIX}*")):
        if not repo_dir.is_dir():
            continue
        repo_id = _repo_id(repo_dir)
        if repo_id in active:
            continue

        if _repo_is_abandoned(repo_dir):
            if has_verified_download(repo_dir):
                # Another revision of this repo is still loadable. Deleting the
                # folder would take its weights with it, so leave the repo and
                # let the blob scan below reclaim only what nothing points at.
                continue
            size, _ = _dir_size_and_newest(repo_dir)
            entries.append(
                CacheEntry(
                    category=CATEGORY_INCOMPLETE_MODEL,
                    name=repo_id,
                    paths=[repo_dir],
                    size_bytes=size,
                )
            )
            continue

        referenced = _referenced_blobs(repo_dir)
        blobs_dir = repo_dir / "blobs"
        if not blobs_dir.is_dir():
            continue

        try:
            blobs = [b for b in blobs_dir.iterdir() if b.is_file() and not b.is_symlink()]
        except OSError:
            continue
        orphans = [b for b in blobs if b.name not in referenced]
        if not orphans:
            continue

        unfinished = [b for b in orphans if b.name.endswith(".incomplete")]
        stale = [b for b in orphans if not b.name.endswith(".incomplete")]
        if unfinished:
            entries.append(
                CacheEntry(
                    category=CATEGORY_INCOMPLETE_MODEL,
                    name=repo_id,
                    paths=unfinished,
                    size_bytes=sum(_file_size(b) for b in unfinished),
                )
            )
        if stale:
            entries.append(
                CacheEntry(
                    category=CATEGORY_ORPHAN_BLOB,
                    name=repo_id,
                    paths=stale,
                    size_bytes=sum(_file_size(b) for b in stale),
                )
            )

    return entries


def _looks_like_our_build(path: Path) -> bool:
    """Whether an unpacked temp folder holds this app's frozen build.

    Every PyInstaller one-file app unpacks into a ``_MEI*`` folder in the same
    temp directory, so a folder's name says nothing about whose it is. Only a
    folder that carries one of our own entry points may be reclaimed: deleting
    another application's runtime out from under it breaks that application.
    """
    try:
        return any(child.name.startswith(OUR_BUILD_MARKERS) for child in path.iterdir())
    except OSError:
        return False


def _scan_app_temp() -> list[CacheEntry]:
    """The unpacked folders a frozen build left in the temp directory."""
    entries: list[CacheEntry] = []
    current = getattr(sys, "_MEIPASS", None)
    now = time.time()

    try:
        candidates = sorted(Path(tempfile.gettempdir()).glob("_MEI*"))
    except OSError:
        return entries

    for path in candidates:
        if not path.is_dir():
            continue
        if current:
            try:
                if path.resolve() == Path(current).resolve():
                    continue
            except OSError:
                pass
        if not _looks_like_our_build(path):
            continue
        size, newest = _dir_size_and_newest(path)
        if newest and now - newest < LIVE_TEMP_DIR_AGE_SECONDS:
            continue
        entries.append(
            CacheEntry(
                category=CATEGORY_APP_TEMP,
                name=path.name,
                paths=[path],
                size_bytes=size,
            )
        )
    return entries


def _scan_app_cache() -> list[CacheEntry]:
    """The voice prompts and combined samples the app keeps in its cache."""
    entries: list[CacheEntry] = []
    cache_dir = config.get_cache_dir()
    if not cache_dir.is_dir():
        return entries

    try:
        files = list(cache_dir.glob("*.prompt")) + list(cache_dir.glob("combined_*.wav"))
    except OSError:
        return entries
    files = [f for f in files if f.is_file()]
    if not files:
        return entries

    entries.append(
        CacheEntry(
            category=CATEGORY_APP_CACHE,
            name=cache_dir.name,
            paths=files,
            size_bytes=sum(_file_size(f) for f in files),
        )
    )
    return entries


def scan_cache() -> list[CacheEntry]:
    """Every pile of files that can be reclaimed.

    Returns:
        The reclaimable entries, biggest first.
    """
    entries = _scan_model_cache() + _scan_app_temp() + _scan_app_cache()
    entries.sort(key=lambda entry: entry.size_bytes, reverse=True)
    return entries


def _remove(entry: CacheEntry) -> bool:
    """Delete the files of one entry.

    Returns:
        True when everything went away.
    """
    ok = True
    for path in entry.paths:
        try:
            if path.is_dir() and not path.is_symlink():
                shutil.rmtree(path)
            else:
                path.unlink(missing_ok=True)
        except OSError as exc:
            logger.warning("Failed to remove %s: %s", path, exc)
            ok = False
    return ok


def clean_cache() -> tuple[list[CacheEntry], int]:
    """Delete every pile of files that can be reclaimed.

    Returns:
        The entries that were removed and how much space they took.
    """
    removed: list[CacheEntry] = []
    for entry in scan_cache():
        if _remove(entry):
            removed.append(entry)
            logger.info(
                "Removed %s (%s), %.1f MB",
                entry.name,
                entry.category,
                entry.size_bytes / (1024 * 1024),
            )
    return removed, sum(entry.size_bytes for entry in removed)
