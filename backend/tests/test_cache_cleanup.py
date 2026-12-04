"""The cache cleanup service: what it finds and what it leaves alone.

Every test builds its own folders, so nothing here touches the real model
cache, the real app cache or the real temp directory.
"""

import os
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from backend.services import cache_cleanup
from backend.utils import download_state


@pytest.fixture(autouse=True)
def isolated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    """Point every place the service looks at the test's own folders."""
    folders = SimpleNamespace(
        hub=tmp_path / "hub",
        cache=tmp_path / "cache",
        temp=tmp_path / "temp",
    )
    for folder in (folders.hub, folders.cache, folders.temp):
        folder.mkdir()

    monkeypatch.setattr(cache_cleanup, "_hf_cache_dir", lambda: folders.hub)
    monkeypatch.setattr("backend.config.get_cache_dir", lambda: folders.cache)
    monkeypatch.setattr(cache_cleanup.tempfile, "gettempdir", lambda: str(folders.temp))
    return folders


def _make_repo(hub: Path, repo_id: str) -> Path:
    """Create an empty cached repo folder and return it."""
    repo_dir = hub / ("models--" + repo_id.replace("/", "--"))
    (repo_dir / "blobs").mkdir(parents=True)
    (repo_dir / "snapshots").mkdir()
    (repo_dir / "refs").mkdir()
    return repo_dir


def _add_blob(repo_dir: Path, name: str, size: int = 1024) -> Path:
    """Write a blob of a given size into the repo folder."""
    blob = repo_dir / "blobs" / name
    blob.write_bytes(b"0" * size)
    return blob


def _link_snapshot(repo_dir: Path, commit: str, blob_name: str) -> None:
    """Point a snapshot entry at a blob, the way HuggingFace does."""
    snapshot = repo_dir / "snapshots" / commit
    snapshot.mkdir(parents=True, exist_ok=True)
    link = snapshot / "model.safetensors"
    link.symlink_to(Path("..") / ".." / "blobs" / blob_name)


def _backdate(path: Path) -> None:
    """Pretend the files in a folder were written long ago."""
    old = time.time() - 3600
    for entry in path.rglob("*"):
        os.utime(entry, (old, old))
    os.utime(path, (old, old))


class TestModelCache:
    """The model folders in the HuggingFace cache."""

    def test_finished_download_is_left_alone(self, isolated: SimpleNamespace):
        """A verified model is still in use and must not be reported."""
        repo_dir = _make_repo(isolated.hub, "acme/voice")
        _add_blob(repo_dir, "abc123")
        _link_snapshot(repo_dir, "commit1", "abc123")
        state = repo_dir / download_state.STATE_DIR_NAME
        state.mkdir()
        (state / "verified-main.json").write_text("{}")

        assert cache_cleanup.scan_cache() == []

    def test_unfinished_download_is_reported_and_removed(self, isolated: SimpleNamespace):
        """A repo that carries the download marker holds nothing usable."""
        repo_dir = _make_repo(isolated.hub, "acme/voice")
        _add_blob(repo_dir, "partial", size=4096)
        state = repo_dir / download_state.STATE_DIR_NAME
        state.mkdir()
        (state / "downloading-main").touch()

        entries = cache_cleanup.scan_cache()
        assert len(entries) == 1
        assert entries[0].category == cache_cleanup.CATEGORY_INCOMPLETE_MODEL
        assert entries[0].size_bytes == 4096

        removed, freed = cache_cleanup.clean_cache()
        assert len(removed) == 1
        assert freed == 4096
        assert not repo_dir.exists()

    def test_incomplete_blob_is_reported(self, isolated: SimpleNamespace):
        """A half-written blob is rubbish even without a marker."""
        repo_dir = _make_repo(isolated.hub, "acme/voice")
        _add_blob(repo_dir, "deadbeef.incomplete", size=2048)

        entries = cache_cleanup.scan_cache()
        assert len(entries) == 1
        assert entries[0].category == cache_cleanup.CATEGORY_INCOMPLETE_MODEL
        assert entries[0].size_bytes == 2048

    def test_orphan_blob_is_reported(self, isolated: SimpleNamespace):
        """A blob no snapshot points at is left over from an old revision."""
        repo_dir = _make_repo(isolated.hub, "acme/voice")
        _add_blob(repo_dir, "used")
        _add_blob(repo_dir, "orphan", size=1024)
        _link_snapshot(repo_dir, "commit1", "used")

        entries = cache_cleanup.scan_cache()
        assert len(entries) == 1
        assert entries[0].category == cache_cleanup.CATEGORY_ORPHAN_BLOB
        assert entries[0].size_bytes == 1024

        cache_cleanup.clean_cache()
        assert (repo_dir / "blobs" / "used").exists()
        assert not (repo_dir / "blobs" / "orphan").exists()

    def test_legacy_marker_folder_is_recognised(self, isolated: SimpleNamespace):
        """A model downloaded before the rename still carries the old folder."""
        repo_dir = _make_repo(isolated.hub, "acme/voice")
        _add_blob(repo_dir, "partial", size=4096)
        state = repo_dir / ".voicebox"
        state.mkdir()
        (state / "downloading-main").touch()

        entries = cache_cleanup.scan_cache()
        assert len(entries) == 1
        assert entries[0].category == cache_cleanup.CATEGORY_INCOMPLETE_MODEL
        assert entries[0].size_bytes == 4096

    def test_legacy_verified_folder_is_left_alone(self, isolated: SimpleNamespace):
        """An install from before the rename must not be swept away."""
        repo_dir = _make_repo(isolated.hub, "acme/voice")
        _add_blob(repo_dir, "abc123")
        _link_snapshot(repo_dir, "commit1", "abc123")
        state = repo_dir / ".voicebox"
        state.mkdir()
        (state / "verified-main.json").write_text("{}")

        assert cache_cleanup.scan_cache() == []

    def test_download_in_flight_is_skipped(self, isolated: SimpleNamespace, monkeypatch: pytest.MonkeyPatch):
        """A model that is downloading right now must not be swept away."""
        repo_dir = _make_repo(isolated.hub, "acme/voice")
        _add_blob(repo_dir, "partial", size=4096)
        state = repo_dir / download_state.STATE_DIR_NAME
        state.mkdir()
        (state / "downloading-main").touch()
        monkeypatch.setattr(cache_cleanup, "_active_repos", lambda: {"acme/voice"})

        assert cache_cleanup.scan_cache() == []


class TestAppTemp:
    """The folders a frozen build unpacks into the temp directory."""

    def test_stale_folder_is_reported_and_removed(self, isolated: SimpleNamespace):
        """A build that was killed leaves its unpacked folder behind."""
        stale = isolated.temp / "_MEI000001"
        stale.mkdir()
        (stale / "listenar-server").write_bytes(b"0" * 8192)
        _backdate(stale)

        entries = cache_cleanup.scan_cache()
        assert len(entries) == 1
        assert entries[0].category == cache_cleanup.CATEGORY_APP_TEMP
        assert entries[0].size_bytes == 8192

        cache_cleanup.clean_cache()
        assert not stale.exists()

    def test_another_applications_folder_is_left_alone(self, isolated: SimpleNamespace):
        """Every PyInstaller app unpacks into the same temp directory."""
        foreign = isolated.temp / "_MEI000003"
        foreign.mkdir()
        (foreign / "some-other-app").write_bytes(b"0" * 8192)
        _backdate(foreign)

        assert cache_cleanup.scan_cache() == []
        assert foreign.exists()

    def test_folder_in_use_is_left_alone(self, isolated: SimpleNamespace, monkeypatch: pytest.MonkeyPatch):
        """The running build's own folder must survive the cleanup."""
        live = isolated.temp / "_MEI000002"
        live.mkdir()
        (live / "listenar-server").write_bytes(b"0" * 8192)
        monkeypatch.setattr(cache_cleanup.sys, "_MEIPASS", str(live), raising=False)

        assert cache_cleanup.scan_cache() == []

    def test_folder_written_to_moments_ago_is_left_alone(self, isolated: SimpleNamespace):
        """A build that is still unpacking its files must not be disturbed."""
        fresh = isolated.temp / "_MEI000003"
        fresh.mkdir()
        (fresh / "library.so").write_bytes(b"0" * 8192)

        assert cache_cleanup.scan_cache() == []


class TestAppCache:
    """The app's own cache folder."""

    def test_prompts_are_reported_and_removed(self, isolated: SimpleNamespace):
        """Voice prompts are rebuilt from the profiles, so they can go."""
        (isolated.cache / "abc.prompt").write_bytes(b"0" * 512)
        (isolated.cache / "combined_1_deadbeef.wav").write_bytes(b"0" * 256)

        entries = cache_cleanup.scan_cache()
        assert len(entries) == 1
        assert entries[0].category == cache_cleanup.CATEGORY_APP_CACHE
        assert entries[0].size_bytes == 768

        removed, freed = cache_cleanup.clean_cache()
        assert len(removed) == 1
        assert freed == 768
        assert list(isolated.cache.iterdir()) == []


class TestRoutes:
    """The endpoints the settings page calls."""

    def test_usage_and_clean(self, isolated: SimpleNamespace):
        """The endpoints report what can go and then get rid of it."""
        from fastapi import FastAPI
        from fastapi.testclient import TestClient

        from backend.routes import cache as cache_routes

        (isolated.cache / "abc.prompt").write_bytes(b"0" * (2 * 1024 * 1024))

        app = FastAPI()
        app.include_router(cache_routes.router)
        client = TestClient(app)

        usage = client.get("/cache/usage").json()
        assert usage["total_mb"] == 2.0
        assert len(usage["items"]) == 1

        cleaned = client.post("/cache/clean").json()
        assert cleaned["removed"] == 1
        assert cleaned["freed_mb"] > 0

        assert client.get("/cache/usage").json()["total_mb"] == 0
