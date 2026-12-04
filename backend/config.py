"""
Configuration module for listenar backend.

Handles data directory configuration for production bundling.
"""

import logging
import os
from pathlib import Path

logger = logging.getLogger(__name__)

# Allow users to override the HuggingFace model download directory.
# Set LISTENAR_MODELS_DIR to an absolute path before starting the server.
# This sets HF_HUB_CACHE so all huggingface_hub downloads go to that path.
_custom_models_dir = os.environ.get("LISTENAR_MODELS_DIR")
if _custom_models_dir:
    os.environ["HF_HUB_CACHE"] = _custom_models_dir
    logger.info("Model download path set to: %s", _custom_models_dir)

# Pick a Hugging Face endpoint this machine can reach, and do it before
# huggingface_hub reads HF_ENDPOINT at import time. A colleague behind a
# mainland-China network cannot reach huggingface.co, and their first model
# download would fail with an error that says nothing about the cause.
from .utils import hf_mirror  # noqa: E402

_hf_endpoint = hf_mirror.resolve_endpoint()
os.environ["HF_ENDPOINT"] = _hf_endpoint
if "huggingface.co" not in _hf_endpoint:
    # The mirror answers metadata requests with absolute redirects, which the
    # library does not follow on its own.
    hf_mirror.enable_redirect_following()
logger.info("Model downloads will use %s", _hf_endpoint)

# Default data directory (used in development)
_data_dir = Path("data").resolve()


def _path_relative_to_any_data_dir(path: Path) -> Path | None:
    """Extract the path within a data dir from an absolute or relative path."""
    parts = path.parts
    for idx, part in enumerate(parts):
        if part != "data":
            continue

        tail = parts[idx + 1 :]
        if tail:
            return Path(*tail)
        return Path()

    return None


def set_data_dir(path: str | Path):
    """
    Set the data directory path.

    The folder holds the database with the user's cloud token and LLM key, so
    it is created for the owner only; the default umask would leave it
    readable by every account on the machine.

    Args:
        path: Path to the data directory
    """
    global _data_dir
    _data_dir = Path(path).resolve()
    _data_dir.mkdir(parents=True, exist_ok=True)
    try:
        _data_dir.chmod(0o700)
    except OSError as e:
        logger.warning("Could not tighten permissions on %s: %s", _data_dir, e)
    logger.info("Data directory set to: %s", _data_dir)


def get_data_dir() -> Path:
    """
    Get the data directory path.

    Returns:
        Path to the data directory
    """
    return _data_dir


def to_storage_path(path: str | Path) -> str:
    """Convert a filesystem path to a DB-safe path relative to the data dir."""
    resolved_path = Path(path).resolve()

    relative_to_any_data_dir = _path_relative_to_any_data_dir(resolved_path)
    if relative_to_any_data_dir is not None:
        return str(relative_to_any_data_dir)

    try:
        return str(resolved_path.relative_to(_data_dir))
    except ValueError:
        return str(resolved_path)


def resolve_storage_path(path: str | Path | None) -> Path | None:
    """Resolve a DB-stored path against the configured data dir."""
    if path is None:
        return None

    stored_path = Path(path)
    # Empty paths (e.g. failed generations) must not resolve to the data
    # dir itself, which exists and would defeat the callers' 404 guards.
    # Path("") is truthy, so check parts rather than the raw value.
    if not stored_path.parts:
        return None
    if stored_path.is_absolute():
        rebased_path = _path_relative_to_any_data_dir(stored_path)
        if rebased_path is not None:
            candidate = (_data_dir / rebased_path).resolve()
            if candidate.exists() or not stored_path.exists():
                return candidate

        return stored_path

    # 0.3.0 records sometimes stored relative paths with the data-dir name
    # baked in (e.g. "data/profiles/..."). Joining those directly with
    # _data_dir produces a spurious "<data_dir>/data/profiles/..." nest.
    if stored_path.parts and stored_path.parts[0] == "data":
        stored_path = (
            Path(*stored_path.parts[1:]) if len(stored_path.parts) > 1 else Path()
        )

    return (_data_dir / stored_path).resolve()


# The database used to be written under the name voicebox.db.  Renaming it
# would leave the voices and generations of an existing install behind, so the
# old file travels along the first time the new name is looked for.
LEGACY_DB_NAMES = ("voicebox.db",)


def _migrate_legacy_db() -> None:
    """Move a database that was written under the old name to the new one."""
    new_path = _data_dir / "listenar.db"
    if new_path.exists() or not _data_dir.exists():
        return
    for legacy_name in LEGACY_DB_NAMES:
        legacy_path = _data_dir / legacy_name
        if not legacy_path.exists():
            continue
        try:
            # SQLite keeps the write-ahead log and the shared-memory index next
            # to the database; they belong to it and have to travel along.
            for suffix in ("-wal", "-shm"):
                sidecar = legacy_path.with_name(legacy_name + suffix)
                if sidecar.exists():
                    sidecar.rename(legacy_path.with_name("listenar.db" + suffix))
            legacy_path.rename(new_path)
            logger.info("Moved the database to its new name: %s", new_path)
        except OSError as exc:
            logger.warning("Could not move %s to %s: %s", legacy_path, new_path, exc)


def get_db_path() -> Path:
    """Get database file path."""
    _migrate_legacy_db()
    return _data_dir / "listenar.db"

def get_profiles_dir() -> Path:
    """Get profiles directory path."""
    path = _data_dir / "profiles"
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_generations_dir() -> Path:
    """Get generations directory path."""
    path = _data_dir / "generations"
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_captures_dir() -> Path:
    """Get captures directory path."""
    path = _data_dir / "captures"
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_cache_dir() -> Path:
    """Get cache directory path."""
    path = _data_dir / "cache"
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_models_dir() -> Path:
    """Get models directory path."""
    path = _data_dir / "models"
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_document_exports_dir() -> Path:
    """Get the directory that holds the MP3 files exported from documents."""
    path = _data_dir / "document_exports"
    path.mkdir(parents=True, exist_ok=True)
    return path


# Listenar Cloud (backup & sync). Two hosts: the web app owns auth + device
# pairing (listenar.sh), the API owns sync + account endpoints
# (api.listenar.sh). Override both for local development, e.g.
# LISTENAR_CLOUD_URL=http://localhost:17592 LISTENAR_CLOUD_API_URL=http://localhost:17593
def get_cloud_web_url() -> str:
    """Base URL of the Listenar Cloud web app (auth + /connect + exchange)."""
    return os.environ.get("LISTENAR_CLOUD_URL", "https://listenar.sh").rstrip("/")


def get_cloud_api_url() -> str:
    """Base URL of the Listenar Cloud API (bearer-authenticated sync/account)."""
    return os.environ.get("LISTENAR_CLOUD_API_URL", "https://api.listenar.sh").rstrip("/")


# Cloud is off by default until the service is deployed. LISTENAR_CLOUD_ENABLED=1
# (or true/yes/on) turns on the /cloud routes and the Settings → General section;
# the desktop sidecar inherits the launcher's environment, so the same variable
# works for a shipped build without a rebuild. Read per request, not at import,
# so a test or a long-lived process sees the current value.
def is_cloud_enabled() -> bool:
    """Whether Listenar Cloud login/sync is enabled for this backend."""
    return os.environ.get("LISTENAR_CLOUD_ENABLED", "").strip().lower() in ("1", "true", "yes", "on")
