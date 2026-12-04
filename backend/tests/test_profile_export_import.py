"""Tests for the voice profile export and import."""

import io
import json
import zipfile

import numpy as np
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend import config
from backend.database import Base, VoiceProfile, get_db
from backend.models import VoiceProfileCreate
from backend.routes.profiles import router as profiles_router
from backend.services import export_import, profiles
from backend.utils.audio import save_audio

REFERENCE_TEXT = "这是参考文本。"
SAMPLE_RATE = 24000


@pytest.fixture
def data_dir(tmp_path):
    """Point the data directory at a temporary folder for one test."""
    previous = config.get_data_dir()
    config.set_data_dir(tmp_path)
    yield tmp_path
    config.set_data_dir(previous)


@pytest.fixture
def db(data_dir):
    """An in-memory database with the profile tables."""
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def client(tmp_path, monkeypatch):
    """An app that serves the profile routes over a temporary database."""
    monkeypatch.setattr(config, "_data_dir", tmp_path)

    engine = create_engine(
        f"sqlite:///{tmp_path / 'test.db'}", connect_args={"check_same_thread": False}
    )
    Base.metadata.create_all(bind=engine)
    session_local = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    app = FastAPI()
    app.include_router(profiles_router)

    def override_get_db():
        db = session_local()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    return TestClient(app)


def _reference_wav(path, seconds=3.0):
    """Write a short tone that passes the reference audio checks."""
    tone = 0.3 * np.sin(np.linspace(0, 2 * np.pi * 220 * seconds, int(SAMPLE_RATE * seconds))).astype(np.float32)
    save_audio(tone, str(path), SAMPLE_RATE)
    return path


async def _cloned_profile(db, name="曦仔"):
    """Create a cloned profile that carries one sample."""
    profile = await profiles.create_profile(
        VoiceProfileCreate(name=name, description="我的声音", language="zh"),
        db,
    )
    wav = _reference_wav(config.get_profiles_dir() / "source.wav")
    await profiles.add_profile_sample(profile.id, str(wav), REFERENCE_TEXT, db)
    return profile


def _manifest(archive_bytes):
    """Read the manifest out of an exported archive."""
    with zipfile.ZipFile(io.BytesIO(archive_bytes)) as archive:
        return json.loads(archive.read("manifest.json"))


def _rewrite_manifest(archive_bytes, profile_updates):
    """Return the archive with some profile fields replaced in its manifest."""
    with zipfile.ZipFile(io.BytesIO(archive_bytes)) as archive:
        members = {name: archive.read(name) for name in archive.namelist()}

    manifest = json.loads(members["manifest.json"])
    manifest["profile"].update(profile_updates)
    members["manifest.json"] = json.dumps(manifest, ensure_ascii=False).encode("utf-8")

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in members.items():
            archive.writestr(name, data)
    return buffer.getvalue()


class TestProfileExport:
    async def test_manifest_carries_every_field_of_the_voice(self, db):
        """The manifest has to describe the voice, not just name it."""
        profile = await _cloned_profile(db)

        manifest = _manifest(export_import.export_profile_to_zip(profile.id, db))

        assert manifest["version"] == "1.1"
        assert manifest["sample_count"] == 1
        assert manifest["profile"]["name"] == "曦仔"
        assert manifest["profile"]["description"] == "我的声音"
        assert manifest["profile"]["language"] == "zh"
        assert manifest["profile"]["voice_type"] == "cloned"

    async def test_archive_holds_the_reference_audio_and_its_text(self, db):
        """The sample travels with the text that was spoken in it."""
        profile = await _cloned_profile(db)

        archive_bytes = export_import.export_profile_to_zip(profile.id, db)
        with zipfile.ZipFile(io.BytesIO(archive_bytes)) as archive:
            names = archive.namelist()
            samples = json.loads(archive.read("samples.json"))

        assert "manifest.json" in names
        assert "samples.json" in names
        assert any(name.startswith("samples/") and name.endswith(".wav") for name in names)
        assert list(samples.values()) == [REFERENCE_TEXT]

    async def test_a_voice_without_reference_audio_is_refused(self, db):
        """There is nothing to carry to the other machine."""
        profile = await profiles.create_profile(VoiceProfileCreate(name="空档案"), db)

        with pytest.raises(ValueError, match="no reference audio"):
            export_import.export_profile_to_zip(profile.id, db)

    async def test_a_preset_voice_exports_without_any_audio(self, db):
        """A built-in voice is described by its metadata alone."""
        profile = await profiles.create_profile(
            VoiceProfileCreate(
                name="Emma",
                language="en",
                voice_type="preset",
                preset_engine="kokoro",
                preset_voice_id="af_heart",
            ),
            db,
        )

        manifest = _manifest(export_import.export_profile_to_zip(profile.id, db))

        assert manifest["profile"]["voice_type"] == "preset"
        assert manifest["profile"]["preset_engine"] == "kokoro"
        assert manifest["profile"]["preset_voice_id"] == "af_heart"


class TestProfileImport:
    async def test_a_cloned_voice_survives_the_round_trip(self, db):
        """The voice that comes back sounds like the one that left."""
        profile = await _cloned_profile(db)
        archive_bytes = export_import.export_profile_to_zip(profile.id, db)

        imported = await export_import.import_profile_from_zip(archive_bytes, db)
        samples = await profiles.get_profile_samples(imported.id, db)

        assert imported.voice_type == "cloned"
        assert imported.language == "zh"
        assert imported.description == "我的声音"
        assert len(samples) == 1
        assert samples[0].reference_text == REFERENCE_TEXT

        audio = config.resolve_storage_path(samples[0].audio_path)
        assert audio is not None
        assert audio.exists()

    async def test_the_second_copy_gets_a_free_name(self, db):
        """Importing twice must not collide with the first copy."""
        profile = await _cloned_profile(db)
        archive_bytes = export_import.export_profile_to_zip(profile.id, db)

        first = await export_import.import_profile_from_zip(archive_bytes, db)
        second = await export_import.import_profile_from_zip(archive_bytes, db)

        assert first.name == "曦仔 (1)"
        assert second.name == "曦仔 (2)"

    async def test_a_preset_voice_keeps_its_engine(self, db):
        """A built-in voice stays built-in on the other machine."""
        profile = await profiles.create_profile(
            VoiceProfileCreate(
                name="Emma",
                language="en",
                voice_type="preset",
                preset_engine="kokoro",
                preset_voice_id="af_heart",
            ),
            db,
        )
        archive_bytes = export_import.export_profile_to_zip(profile.id, db)

        imported = await export_import.import_profile_from_zip(archive_bytes, db)

        assert imported.voice_type == "preset"
        assert imported.preset_engine == "kokoro"
        assert imported.preset_voice_id == "af_heart"
        assert imported.default_engine == "kokoro"

    async def test_a_preset_voice_this_build_does_not_list_still_imports(self, db):
        """An archive from a newer build carries a voice id this one has never heard of."""
        profile = await profiles.create_profile(
            VoiceProfileCreate(
                name="未来音色",
                language="en",
                voice_type="preset",
                preset_engine="kokoro",
                preset_voice_id="af_heart",
            ),
            db,
        )
        archive_bytes = export_import.export_profile_to_zip(profile.id, db)
        archive_bytes = _rewrite_manifest(
            archive_bytes, {"preset_voice_id": "af_voice_from_2031"}
        )

        imported = await export_import.import_profile_from_zip(archive_bytes, db)

        assert imported.voice_type == "preset"
        assert imported.preset_voice_id == "af_voice_from_2031"

    async def test_a_name_at_the_length_limit_still_gets_a_free_suffix(self, db):
        """The uniqueness suffix has to fit inside the 100-character limit."""
        long_name = "声" * 100
        profile = await profiles.create_profile(
            VoiceProfileCreate(
                name=long_name,
                language="en",
                voice_type="preset",
                preset_engine="kokoro",
                preset_voice_id="af_heart",
            ),
            db,
        )
        archive_bytes = export_import.export_profile_to_zip(profile.id, db)

        imported = await export_import.import_profile_from_zip(archive_bytes, db)

        assert imported.name != long_name
        assert len(imported.name) <= 100
        assert imported.name.endswith(" (1)")

    async def test_a_designed_voice_keeps_its_prompt(self, db):
        """A voice made from a description is rebuilt from that description."""
        profile = await profiles.create_profile(
            VoiceProfileCreate(
                name="设计音",
                language="zh",
                voice_type="designed",
                design_prompt="一个沉稳的中年男声",
            ),
            db,
        )
        archive_bytes = export_import.export_profile_to_zip(profile.id, db)

        imported = await export_import.import_profile_from_zip(archive_bytes, db)

        assert imported.voice_type == "designed"
        assert imported.design_prompt == "一个沉稳的中年男声"

    async def test_the_personality_and_the_effects_travel_too(self, db):
        """How the voice talks is part of the voice."""
        profile = await _cloned_profile(db)
        row = db.query(VoiceProfile).filter_by(id=profile.id).first()
        row.personality = "语速偏慢，像在讲故事"
        row.effects_chain = json.dumps([{"type": "reverb", "params": {"mix": 0.2}}])
        db.commit()

        archive_bytes = export_import.export_profile_to_zip(profile.id, db)
        imported = await export_import.import_profile_from_zip(archive_bytes, db)

        imported_row = db.query(VoiceProfile).filter_by(id=imported.id).first()
        assert imported_row.personality == "语速偏慢，像在讲故事"
        assert json.loads(imported_row.effects_chain) == [{"type": "reverb", "params": {"mix": 0.2}}]

    async def test_an_archive_of_the_first_version_still_imports(self, db):
        """Archives written by an older build keep working."""
        wav = _reference_wav(config.get_profiles_dir() / "old.wav")
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr(
                "manifest.json",
                json.dumps({
                    "version": "1.0",
                    "profile": {"name": "老档案", "description": "旧版", "language": "zh"},
                    "has_avatar": False,
                }),
            )
            archive.writestr("samples.json", json.dumps({"a.wav": REFERENCE_TEXT}))
            archive.writestr("samples/a.wav", wav.read_bytes())

        imported = await export_import.import_profile_from_zip(buffer.getvalue(), db)
        samples = await profiles.get_profile_samples(imported.id, db)

        assert imported.name == "老档案"
        assert imported.voice_type == "cloned"
        assert len(samples) == 1
        assert samples[0].reference_text == REFERENCE_TEXT

    async def test_a_broken_archive_leaves_no_half_built_voice(self, db):
        """A voice that failed to arrive must not stay behind as a husk."""
        before = db.query(VoiceProfile).count()
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr(
                "manifest.json",
                json.dumps({
                    "version": "1.1",
                    "profile": {"name": "坏档案", "language": "zh", "voice_type": "cloned"},
                }),
            )
            archive.writestr("samples.json", json.dumps({"missing.wav": REFERENCE_TEXT}))

        with pytest.raises(ValueError, match="Sample file not found"):
            await export_import.import_profile_from_zip(buffer.getvalue(), db)

        assert db.query(VoiceProfile).count() == before
        assert db.query(VoiceProfile).filter_by(name="坏档案").first() is None

    async def test_audio_that_is_not_audio_leaves_no_half_built_voice(self, db):
        """The failure comes after the profile exists, so it has to be undone."""
        before = db.query(VoiceProfile).count()
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr(
                "manifest.json",
                json.dumps({
                    "version": "1.1",
                    "profile": {"name": "假音频", "language": "zh", "voice_type": "cloned"},
                }),
            )
            archive.writestr("samples.json", json.dumps({"fake.wav": REFERENCE_TEXT}))
            archive.writestr("samples/fake.wav", b"this is not a wav file")

        with pytest.raises(ValueError, match="Invalid reference audio"):
            await export_import.import_profile_from_zip(buffer.getvalue(), db)

        assert db.query(VoiceProfile).count() == before
        assert db.query(VoiceProfile).filter_by(name="假音频").first() is None

    async def test_a_file_that_is_not_an_archive_is_refused(self, db):
        """Any other file is rejected before it can touch the database."""
        with pytest.raises(ValueError, match="Invalid ZIP file"):
            await export_import.import_profile_from_zip(b"not a zip file", db)


class TestProfileArchiveRoutes:
    def test_a_voice_travels_over_http(self, client, tmp_path):
        """The whole trip a user makes: create, sample, export, import."""
        created = client.post("/profiles", json={"name": "曦仔", "language": "zh"})
        assert created.status_code == 200
        profile_id = created.json()["id"]

        wav = _reference_wav(tmp_path / "source.wav")
        with wav.open("rb") as handle:
            sample = client.post(
                f"/profiles/{profile_id}/samples",
                files={"file": ("source.wav", handle, "audio/wav")},
                data={"reference_text": REFERENCE_TEXT},
            )
        assert sample.status_code == 200

        exported = client.get(f"/profiles/{profile_id}/export")
        assert exported.status_code == 200
        assert exported.headers["content-type"] == "application/zip"
        disposition = exported.headers["content-disposition"]
        assert "filename*=UTF-8''" in disposition
        assert ".listenar.zip" in disposition

        with zipfile.ZipFile(io.BytesIO(exported.content)) as archive:
            assert "manifest.json" in archive.namelist()

        imported = client.post(
            "/profiles/import",
            files={"file": ("profile.listenar.zip", exported.content, "application/zip")},
        )
        assert imported.status_code == 200
        assert imported.json()["name"] == "曦仔 (1)"
        assert imported.json()["sample_count"] == 1

    def test_a_voice_without_reference_audio_is_refused_over_http(self, client):
        """The route explains itself instead of failing quietly."""
        created = client.post("/profiles", json={"name": "空档案", "language": "zh"})
        assert created.status_code == 200

        exported = client.get(f"/profiles/{created.json()['id']}/export")
        assert exported.status_code == 400
        assert "no reference audio" in exported.json()["detail"]
