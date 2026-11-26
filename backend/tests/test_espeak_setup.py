"""Tests for the espeak-ng data path fix in ``backend.utils.espeak_setup``."""

import os
from pathlib import Path

from backend.utils import espeak_setup


def _make_data_dir(root: Path) -> Path:
    data_dir = root / espeak_setup._DATA_DIR_NAME
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / "phontab").write_bytes(b"stub")
    return data_dir


def test_long_data_path_is_staged_under_a_short_path(tmp_path, monkeypatch):
    """A deep install path must be staged somewhere espeak-ng can use."""
    deep = tmp_path / ("a" * 60) / ("b" * 60) / "espeakng_loader"
    data_dir = _make_data_dir(deep)

    monkeypatch.setattr(espeak_setup, "_package_data_dir", lambda: data_dir)
    monkeypatch.setattr(espeak_setup.tempfile, "gettempdir", lambda: str(tmp_path / "t"))

    staged = espeak_setup._stage_data_dir(data_dir)

    assert staged is not None
    assert staged != data_dir.parent
    assert len(str(staged)) < len(str(data_dir.parent))
    assert (staged / espeak_setup._DATA_DIR_NAME / "phontab").exists()


def test_short_data_path_is_used_as_is(tmp_path, monkeypatch):
    data_dir = _make_data_dir(tmp_path / "short")

    monkeypatch.setattr(espeak_setup, "_package_data_dir", lambda: data_dir)
    # Pretend every path is short enough so the data directory is used as-is.
    monkeypatch.setattr(espeak_setup, "_MAX_PATH_LENGTH", 10_000)

    staged = espeak_setup._stage_data_dir(data_dir)

    assert staged == data_dir.parent


def test_ensure_sets_the_phonemizer_data_path(tmp_path, monkeypatch):
    data_dir = _make_data_dir(tmp_path / "pkg")

    monkeypatch.setattr(espeak_setup, "_package_data_dir", lambda: data_dir)
    monkeypatch.setattr(espeak_setup, "_MAX_PATH_LENGTH", 10_000)

    recorded = {}

    class FakeWrapper:
        @classmethod
        def set_data_path(cls, path):
            recorded["path"] = path

    import phonemizer.backend.espeak.wrapper as wrapper_module

    monkeypatch.setattr(wrapper_module, "EspeakWrapper", FakeWrapper)

    result = espeak_setup.ensure_espeak_data_path()

    assert result == str(data_dir.parent)
    assert recorded["path"] == str(data_dir.parent)


def test_missing_package_is_not_fatal(monkeypatch):
    monkeypatch.setattr(espeak_setup, "_package_data_dir", lambda: None)
    assert espeak_setup.ensure_espeak_data_path() is None


def test_staged_directory_is_reachable(tmp_path, monkeypatch):
    """The staged path must actually point at the espeak-ng data."""
    data_dir = _make_data_dir(tmp_path / "pkg")

    monkeypatch.setattr(espeak_setup, "_package_data_dir", lambda: data_dir)
    monkeypatch.setattr(espeak_setup.tempfile, "gettempdir", lambda: str(tmp_path / "t"))

    staged = espeak_setup._stage_data_dir(data_dir)

    assert staged is not None
    assert os.path.isfile(str(Path(staged) / espeak_setup._DATA_DIR_NAME / "phontab"))
