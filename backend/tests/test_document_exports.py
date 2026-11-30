"""Tests for the background document export: the MP3 file, the progress and the job list."""

import asyncio
import json
import time

import numpy as np
import pytest
import soundfile as sf

from backend import config
from backend.services import document_exports, documents, narration

MARKDOWN = """# 设计说明

豆芽儿·聆章 完全离线运行。

## 合成管线

- 第一步：切分文档
- 第二步：合成段落
"""


@pytest.fixture
def data_dir(tmp_path):
    """Point the data directory at a temporary folder for one test."""
    previous = config.get_data_dir()
    config.set_data_dir(tmp_path)
    config.get_document_exports_dir()
    yield tmp_path
    config.set_data_dir(previous)


@pytest.fixture(autouse=True)
def clean_registry():
    """Start every test with an empty job list."""
    document_exports._jobs.clear()
    document_exports._tasks.clear()
    yield
    document_exports._jobs.clear()
    document_exports._tasks.clear()


@pytest.fixture
def session():
    """A small document ready to be spoken."""
    return documents.build_session("/tmp/设计说明.md", MARKDOWN, doc_id="doc-1")


@pytest.fixture
def speak(monkeypatch):
    """Replace the engine with a tone, so the test needs no model."""
    sample_rate = 24000
    calls: list[str] = []

    async def fake_synthesize(chunk, **kwargs):
        calls.append(chunk.text)
        return np.zeros(sample_rate // 2, dtype=np.float32), sample_rate

    async def fake_prepare(engine, model_size=None):
        return model_size or "0.6B"

    async def fake_voice_prompt(job):
        return {"voice_type": "cloned"}

    monkeypatch.setattr(narration, "synthesize_chunk", fake_synthesize)
    monkeypatch.setattr(narration, "prepare_engine", fake_prepare)
    monkeypatch.setattr(document_exports, "_build_voice_prompt", fake_voice_prompt)
    return calls


async def wait_for_job(job, timeout: float = 10.0) -> None:
    """Wait until a job reaches a state it will not leave on its own."""
    deadline = time.monotonic() + timeout
    while job.status in (document_exports.STATUS_PENDING, document_exports.STATUS_RUNNING):
        if time.monotonic() > deadline:
            raise AssertionError(f"The job did not finish: {job.status}")
        await asyncio.sleep(0.01)


class TestResample:
    def test_keeps_the_duration(self):
        audio = np.ones(24000, dtype=np.float32)
        resampled = document_exports._resample(audio, 24000, 16000)
        assert len(resampled) == 16000

    def test_leaves_the_same_rate_alone(self):
        audio = np.ones(100, dtype=np.float32)
        assert document_exports._resample(audio, 24000, 24000) is audio


class TestExportWorker:
    @pytest.mark.asyncio
    async def test_writes_a_playable_mp3(self, data_dir, session, speak):
        job = document_exports.start_export(
            session=session,
            profile_id="profile-1",
            engine="qwen",
        )
        await wait_for_job(job)

        assert job.status == document_exports.STATUS_DONE
        assert job.completed_chunks == len(session.chunks)
        assert job.progress == 1.0
        assert job.error is None

        audio_path = data_dir / "document_exports" / f"{job.id}.mp3"
        assert audio_path.exists()
        assert job.audio_size == audio_path.stat().st_size

        info = sf.info(str(audio_path))
        assert info.format == "MP3"
        assert info.samplerate == 24000

    @pytest.mark.asyncio
    async def test_speaks_every_chunk(self, data_dir, session, speak):
        job = document_exports.start_export(
            session=session,
            profile_id="profile-1",
            engine="qwen",
        )
        await wait_for_job(job)

        assert len(speak) == len(session.chunks)

    @pytest.mark.asyncio
    async def test_reports_a_failure(self, data_dir, session, monkeypatch):
        async def broken(chunk, **kwargs):
            raise RuntimeError("the engine gave up")

        async def fake_prepare(engine, model_size=None):
            return model_size or "0.6B"

        async def fake_voice_prompt(job):
            return {"voice_type": "cloned"}

        monkeypatch.setattr(narration, "synthesize_chunk", broken)
        monkeypatch.setattr(narration, "prepare_engine", fake_prepare)
        monkeypatch.setattr(document_exports, "_build_voice_prompt", fake_voice_prompt)

        job = document_exports.start_export(
            session=session,
            profile_id="profile-1",
            engine="qwen",
        )
        await wait_for_job(job)

        assert job.status == document_exports.STATUS_FAILED
        assert "the engine gave up" in job.error
        assert job.finished_at is not None


class TestDeletedJob:
    @pytest.mark.asyncio
    async def test_a_deleted_job_is_not_written_back(self, data_dir, session, monkeypatch):
        """Deleting a running export must not leave a file behind.

        The worker keeps writing its progress while it speaks. Without a
        guard, the last write after the deletion would put the job back on
        disk and it would come back at the next start.
        """
        started = asyncio.Event()
        release = asyncio.Event()

        async def slow_synthesize(chunk, **kwargs):
            started.set()
            await release.wait()
            return np.zeros(12000, dtype=np.float32), 24000

        async def fake_prepare(engine, model_size=None):
            return model_size or "0.6B"

        async def fake_voice_prompt(job):
            return {"voice_type": "cloned"}

        monkeypatch.setattr(narration, "synthesize_chunk", slow_synthesize)
        monkeypatch.setattr(narration, "prepare_engine", fake_prepare)
        monkeypatch.setattr(document_exports, "_build_voice_prompt", fake_voice_prompt)

        job = document_exports.start_export(session=session, profile_id="p", engine="qwen")
        await asyncio.wait_for(started.wait(), timeout=10)

        job_file = data_dir / "document_exports" / f"{job.id}.json"
        assert job_file.exists()

        assert document_exports.delete_job(job.id) is True
        assert job_file.exists() is False

        release.set()
        await asyncio.sleep(0.2)

        assert job_file.exists() is False
        assert document_exports.get_job(job.id) is None
        assert document_exports.list_jobs() == []


class TestJobList:
    @pytest.mark.asyncio
    async def test_lists_the_jobs_newest_first(self, data_dir, session, speak):
        first = document_exports.start_export(session=session, profile_id="p", engine="qwen")
        first.created_at = "2026-01-01T00:00:00+00:00"
        second = document_exports.start_export(session=session, profile_id="p", engine="qwen")
        second.created_at = "2026-01-02T00:00:00+00:00"

        listed = document_exports.list_jobs()
        assert [job.id for job in listed[:2]] == [second.id, first.id]

        await wait_for_job(first)
        await wait_for_job(second)

    @pytest.mark.asyncio
    async def test_cancels_a_job(self, data_dir, session, speak):
        job = document_exports.start_export(session=session, profile_id="p", engine="qwen")
        assert document_exports.cancel_job(job.id) is True
        assert job.status == document_exports.STATUS_CANCELLED

        await asyncio.sleep(0.05)

    @pytest.mark.asyncio
    async def test_deletes_a_job_and_its_files(self, data_dir, session, speak):
        job = document_exports.start_export(session=session, profile_id="p", engine="qwen")
        job_id = job.id

        assert document_exports.delete_job(job_id) is True
        assert document_exports.get_job(job_id) is None
        assert not (data_dir / "document_exports" / f"{job_id}.json").exists()

        await asyncio.sleep(0.05)

    @pytest.mark.asyncio
    async def test_forgets_an_unknown_job(self, data_dir):
        assert document_exports.cancel_job("nope") is False
        assert document_exports.delete_job("nope") is False


class TestSavedJobs:
    @pytest.mark.asyncio
    async def test_marks_an_interrupted_job_as_failed(self, data_dir, session, speak):
        job = document_exports.start_export(session=session, profile_id="p", engine="qwen")
        job.status = document_exports.STATUS_RUNNING
        document_exports._persist(job)
        await wait_for_job(job)

        job.status = document_exports.STATUS_RUNNING
        document_exports._persist(job)

        document_exports._jobs.clear()
        document_exports.load_jobs()

        restored = document_exports.get_job(job.id)
        assert restored is not None
        assert restored.status == document_exports.STATUS_FAILED
        assert "stopped" in restored.error

    @pytest.mark.asyncio
    async def test_keeps_a_finished_job(self, data_dir, session, speak):
        job = document_exports.start_export(session=session, profile_id="p", engine="qwen")
        await wait_for_job(job)

        document_exports._jobs.clear()
        document_exports.load_jobs()

        restored = document_exports.get_job(job.id)
        assert restored is not None
        assert restored.status == document_exports.STATUS_DONE

    def test_ignores_a_broken_file(self, data_dir):
        (data_dir / "document_exports" / "broken.json").write_text("{not json", encoding="utf-8")
        document_exports._jobs.clear()
        document_exports.load_jobs()
        assert document_exports.get_job("broken") is None


class TestJobModel:
    @pytest.mark.asyncio
    async def test_maps_the_job_to_the_api(self, data_dir, session, speak):
        job = document_exports.start_export(session=session, profile_id="p", engine="qwen")
        await wait_for_job(job)
        job.completed_chunks = 2
        job.total_chunks = 4

        model = document_exports.to_model(job)
        assert model.id == job.id
        assert model.doc_id == session.doc_id
        assert model.title == session.title
        assert model.progress == 0.5
        assert model.status == job.status
        assert model.engine == "qwen"

    @pytest.mark.asyncio
    async def test_survives_a_round_trip_through_json(self, data_dir, session, speak):
        job = document_exports.start_export(session=session, profile_id="p", engine="qwen")
        await wait_for_job(job)

        saved = json.loads((data_dir / "document_exports" / f"{job.id}.json").read_text(encoding="utf-8"))
        assert saved["id"] == job.id
        assert saved["doc_id"] == session.doc_id
