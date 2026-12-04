"""Tests for the limits that keep an upload and an archive from eating the process."""

import io
import zipfile

import pytest
from fastapi import HTTPException, UploadFile
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.database import Base
from backend.services import settings as settings_service
from backend.services.export_import import _check_archive, _read_member
from backend.utils.uploads import read_upload_bytes, save_upload_to_temp


def _upload(payload: bytes, name: str = "clip.bin") -> UploadFile:
    return UploadFile(file=io.BytesIO(payload), filename=name)


class TestUploadCeiling:
    async def test_a_small_upload_comes_back_whole(self):
        assert await read_upload_bytes(_upload(b"hello"), max_bytes=1024) == b"hello"

    async def test_an_oversized_upload_is_refused(self):
        with pytest.raises(HTTPException) as excinfo:
            await read_upload_bytes(_upload(b"x" * 4096), max_bytes=1024)

        assert excinfo.value.status_code == 413

    async def test_a_temp_copy_of_a_small_upload_survives(self, tmp_path):
        path = await save_upload_to_temp(_upload(b"hello"), max_bytes=1024, suffix=".wav")
        try:
            assert path.suffix == ".wav"
            assert path.read_bytes() == b"hello"
        finally:
            path.unlink(missing_ok=True)

    async def test_an_oversized_temp_copy_is_refused_and_removed(self):
        with pytest.raises(HTTPException):
            await save_upload_to_temp(_upload(b"x" * 4096), max_bytes=1024, suffix=".wav")


class TestArchiveBudget:
    def _archive(self, members):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            for name, data in members.items():
                archive.writestr(name, data)
        buffer.seek(0)
        return zipfile.ZipFile(buffer)

    def test_a_normal_archive_passes(self):
        with self._archive({"manifest.json": "{}", "samples/a.wav": b"\0" * 64}) as archive:
            _check_archive(archive)

    def test_too_many_members_are_refused(self):
        members = {f"file-{index}.txt": "x" for index in range(600)}
        with self._archive(members) as archive, pytest.raises(ValueError, match="at most"):
            _check_archive(archive)

    def test_a_member_that_lies_about_its_size_is_caught_on_read(self):
        with (
            self._archive({"big.bin": b"\0" * (4 * 1024 * 1024)}) as archive,
            pytest.raises(ValueError, match="expands to more than"),
        ):
            _read_member(archive, "big.bin", limit=1024)

    def test_a_member_within_its_limit_reads(self):
        with self._archive({"small.bin": b"abc"}) as archive:
            assert _read_member(archive, "small.bin", limit=1024) == b"abc"


class TestApiKeyStaysWithItsEndpoint:
    @pytest.fixture
    def db(self, monkeypatch, tmp_path):
        engine = create_engine(
            f"sqlite:///{tmp_path / 'test.db'}", connect_args={"check_same_thread": False}
        )
        Base.metadata.create_all(bind=engine)
        sessions = sessionmaker(autocommit=False, autoflush=False, bind=engine)
        monkeypatch.setattr(settings_service, "_sync_llm_backend_config", lambda row: None)
        return sessions()

    def test_changing_the_endpoint_drops_the_stored_key(self, db):
        settings_service.update_capture_settings(
            db,
            {
                "custom_llm_endpoint": "https://api.example.com/v1",
                "custom_llm_model": "gpt-4o-mini",
                "custom_llm_api_key": "sk-secret",
            },
        )

        row = settings_service.update_capture_settings(
            db, {"custom_llm_endpoint": "http://attacker.example/v1"}
        )

        assert row.custom_llm_endpoint == "http://attacker.example/v1"
        assert row.custom_llm_api_key is None

    def test_a_new_key_for_the_new_endpoint_is_kept(self, db):
        settings_service.update_capture_settings(
            db,
            {"custom_llm_endpoint": "https://api.example.com/v1", "custom_llm_api_key": "sk-old"},
        )

        row = settings_service.update_capture_settings(
            db,
            {"custom_llm_endpoint": "https://other.example.com/v1", "custom_llm_api_key": "sk-new"},
        )

        assert row.custom_llm_api_key == "sk-new"

    def test_an_untouched_endpoint_keeps_its_key(self, db):
        settings_service.update_capture_settings(
            db,
            {"custom_llm_endpoint": "https://api.example.com/v1", "custom_llm_api_key": "sk-secret"},
        )

        row = settings_service.update_capture_settings(db, {"stt_model": "base"})

        assert row.custom_llm_api_key == "sk-secret"
