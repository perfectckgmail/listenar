"""Track which HuggingFace snapshots Listenar has verified as complete.

The HF cache only records which files landed, not which files a model needs,
so a download that dies after the main weights arrive looks finished. Each
repo cache gets a small ``.listenar`` directory (ignored by
``huggingface_hub.scan_cache_dir``) holding:

- ``downloading-<revision>``: written before a download starts, removed only
  once the download is verified. While it exists the model is not installed.
- ``verified-<revision>.json``: the snapshot's file list, recorded after the
  model loaded successfully. Every listed file must exist for the model to
  count as installed.

Installs that predate the rename still carry the old ``.voicebox`` folder, so
every lookup falls back to it and a rename never loses track of a model.
"""

import json
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

STATE_DIR_NAME = ".listenar"
LEGACY_STATE_DIR_NAMES = (".voicebox",)
DEFAULT_REVISION = "main"

_MARKER_PREFIX = "downloading-"
_RECORD_PREFIX = "verified-"
_RECORD_SUFFIX = ".json"


def repo_cache_dir(hf_repo: str) -> Path:
    from huggingface_hub import constants as hf_constants

    return Path(hf_constants.HF_HUB_CACHE) / ("models--" + hf_repo.replace("/", "--"))


def state_dirs(repo_dir: Path) -> list[Path]:
    """The marker folders of a repo cache folder that exist on disk."""
    names = (STATE_DIR_NAME, *LEGACY_STATE_DIR_NAMES)
    return [repo_dir / name for name in names if (repo_dir / name).is_dir()]


def has_incomplete_download(repo_dir: Path) -> bool:
    """Whether a download of the repo started and never finished.

    The marker is written before a download and the verified record only once
    the weights are in place, so a marker without a record for the same
    revision holds nothing usable. Markers and records are matched by
    revision, because a repo may hold them in different folders after the
    rename.
    """
    return bool(_marker_revisions(repo_dir) - _verified_revisions(repo_dir))


def has_verified_download(repo_dir: Path) -> bool:
    """Whether any revision of this repo was verified as complete.

    A repo can hold a usable revision next to a marker for one that was
    cancelled, and reclaiming the whole folder would take the usable weights
    with it.
    """
    return bool(_verified_revisions(repo_dir))


def _marker_revisions(repo_dir: Path) -> set[str]:
    return {
        path.name[len(_MARKER_PREFIX) :]
        for folder in state_dirs(repo_dir)
        for path in folder.glob(f"{_MARKER_PREFIX}*")
    }


def _verified_revisions(repo_dir: Path) -> set[str]:
    return {
        path.name[len(_RECORD_PREFIX) : -len(_RECORD_SUFFIX)]
        for folder in state_dirs(repo_dir)
        for path in folder.glob(f"{_RECORD_PREFIX}*{_RECORD_SUFFIX}")
    }


def clear_download_marker(hf_repo: str, revision: str = DEFAULT_REVISION) -> None:
    """Forget a download that was cancelled or failed.

    The marker is what marks a repo as abandoned, so leaving it behind would
    make the next cache cleanup delete the whole folder.
    """
    _marker_path(hf_repo, revision).unlink(missing_ok=True)


def _find_marker(repo_dir: Path, revision: str) -> Path | None:
    """The in-progress marker of a revision, wherever it still lives."""
    filename = f"{_MARKER_PREFIX}{revision.replace('/', '--')}"
    for folder in state_dirs(repo_dir):
        candidate = folder / filename
        if candidate.exists():
            return candidate
    return None


def _find_record(repo_dir: Path, revision: str) -> Path | None:
    """The verified record of a revision, wherever it still lives."""
    filename = f"{_RECORD_PREFIX}{revision.replace('/', '--')}{_RECORD_SUFFIX}"
    for folder in state_dirs(repo_dir):
        candidate = folder / filename
        if candidate.exists():
            return candidate
    return None


def _marker_path(hf_repo: str, revision: str) -> Path:
    repo_dir = repo_cache_dir(hf_repo)
    found = _find_marker(repo_dir, revision)
    if found is not None:
        return found
    return repo_dir / STATE_DIR_NAME / f"{_MARKER_PREFIX}{revision.replace('/', '--')}"


def _record_path(hf_repo: str, revision: str) -> Path:
    repo_dir = repo_cache_dir(hf_repo)
    found = _find_record(repo_dir, revision)
    if found is not None:
        return found
    filename = f"{_RECORD_PREFIX}{revision.replace('/', '--')}{_RECORD_SUFFIX}"
    return repo_dir / STATE_DIR_NAME / filename


def _resolve_commit(hf_repo: str, revision: str) -> str | None:
    ref = repo_cache_dir(hf_repo) / "refs" / revision
    if ref.is_file():
        return ref.read_text().strip() or None
    if (repo_cache_dir(hf_repo) / "snapshots" / revision).is_dir():
        return revision
    return None


def mark_download_started(hf_repo: str, revision: str = DEFAULT_REVISION) -> None:
    marker = _marker_path(hf_repo, revision)
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.touch()


def is_download_in_progress(hf_repo: str, revision: str = DEFAULT_REVISION) -> bool:
    return _marker_path(hf_repo, revision).exists()


def mark_download_verified(hf_repo: str, revision: str = DEFAULT_REVISION) -> bool:
    """Record the snapshot's file list and clear the in-progress marker.

    Returns False (leaving any marker in place) when there is no snapshot
    for *revision* to record.
    """
    commit = _resolve_commit(hf_repo, revision)
    snapshot = repo_cache_dir(hf_repo) / "snapshots" / commit if commit else None
    if snapshot is None or not snapshot.is_dir():
        logger.warning("No snapshot of %s@%s to verify", hf_repo, revision)
        return False

    files = sorted(p.relative_to(snapshot).as_posix() for p in snapshot.rglob("*") if p.is_file())
    record = _record_path(hf_repo, revision)
    record.parent.mkdir(parents=True, exist_ok=True)
    record.write_text(json.dumps({"commit": commit, "files": files}))
    _marker_path(hf_repo, revision).unlink(missing_ok=True)
    return True


def verified_snapshot_complete(hf_repo: str, revision: str = DEFAULT_REVISION) -> bool | None:
    """Whether every recorded file exists in the snapshot *revision* points at.

    Returns None when no record exists (e.g. a model downloaded by an older
    Listenar), so callers can fall back to their own heuristic.
    """
    record = _record_path(hf_repo, revision)
    if not record.exists():
        return None
    try:
        data = json.loads(record.read_text())
        commit = _resolve_commit(hf_repo, revision) or data["commit"]
        files = data["files"]
    except (OSError, ValueError, KeyError, TypeError):
        logger.warning("Unreadable download record for %s, ignoring it", hf_repo)
        return None

    snapshot = repo_cache_dir(hf_repo) / "snapshots" / commit
    return bool(files) and all((snapshot / name).is_file() for name in files)
