"""Tests for the live progress of a running generation."""

import json
import time

import numpy as np
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.database import Base, Generation, get_db
from backend.routes.generations import router as generations_router
from backend.utils.chunked_tts import GenerationStoppedError, generate_chunked
from backend.utils.generation_progress import GenerationProgressTracker

SAMPLE_RATE = 1000


class FakeBackend:
    """A TTS backend that returns a tone for every chunk."""

    def __init__(self):
        self.calls = []

    async def generate(self, text, *_args):
        self.calls.append(text)
        return np.full(SAMPLE_RATE, 0.2, dtype=np.float32), SAMPLE_RATE


@pytest.fixture
def client(tmp_path):
    """An app that serves the generation routes over a temporary database."""
    engine = create_engine(
        f"sqlite:///{tmp_path / 'test.db'}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(bind=engine)
    session_local = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    app = FastAPI()
    app.include_router(generations_router)

    def override_get_db():
        db = session_local()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    return TestClient(app)


def _make_generation(db, status="generating"):
    """Insert a generation row in the given status."""
    row = Generation(
        id="gen-progress-1",
        profile_id="profile-1",
        text="你好，世界。",
        language="zh",
        status=status,
    )
    db.add(row)
    db.commit()
    return row


def _first_event(response):
    """Read the first SSE payload out of a streamed response."""
    for line in response.iter_lines():
        if line.startswith("data: "):
            return json.loads(line[len("data: ") :])
    raise AssertionError("the status stream produced no event")


@pytest.mark.asyncio
async def test_long_text_reports_every_chunk():
    backend = FakeBackend()
    reported = []

    text = " ".join(f"第{i}句话。" for i in range(40))
    await generate_chunked(
        backend,
        text,
        {},
        max_chunk_chars=100,
        crossfade_ms=0,
        progress_callback=lambda done, total: reported.append((done, total)),
    )

    total = len(backend.calls)
    assert total > 1
    assert reported == [(done, total) for done in range(total + 1)]


@pytest.mark.asyncio
async def test_short_text_reports_a_single_chunk():
    backend = FakeBackend()
    reported = []

    await generate_chunked(
        backend,
        "短短一句话。",
        {},
        max_chunk_chars=800,
        crossfade_ms=0,
        progress_callback=lambda done, total: reported.append((done, total)),
    )

    assert reported == [(0, 1), (1, 1)]


@pytest.mark.asyncio
async def test_a_stop_request_ends_the_synthesis_between_chunks():
    """Cancelling the task cannot reach the thread, so the flag is the stop."""
    backend = FakeBackend()
    calls = {"count": 0}

    def should_stop():
        calls["count"] += 1
        return calls["count"] > 2

    text = " ".join(f"第{i}句话。" for i in range(40))
    with pytest.raises(GenerationStoppedError):
        await generate_chunked(
            backend,
            text,
            {},
            max_chunk_chars=100,
            crossfade_ms=0,
            should_stop=should_stop,
        )

    # The check runs once up front and once before every chunk, so a request
    # that arrives after the first chunk ends the synthesis there.
    assert len(backend.calls) == 1


@pytest.mark.asyncio
async def test_progress_callback_is_optional():
    backend = FakeBackend()

    audio, sample_rate = await generate_chunked(
        backend,
        "短短一句话。",
        {},
        max_chunk_chars=800,
        crossfade_ms=0,
    )

    assert sample_rate == SAMPLE_RATE
    assert len(audio) == SAMPLE_RATE


def test_tracker_clamps_the_percentage():
    tracker = GenerationProgressTracker()

    tracker.update("a", percent=140, stage="generating")
    assert tracker.get("a").percent == 100

    tracker.update("a", percent=-5, stage="generating")
    assert tracker.get("a").percent == 0


def test_tracker_forgets_a_cleared_generation():
    tracker = GenerationProgressTracker()
    tracker.update("a", percent=50, stage="generating")

    tracker.clear("a")

    assert tracker.get("a") is None


def test_tracker_sweeps_abandoned_entries():
    tracker = GenerationProgressTracker()
    tracker.update("a", percent=50, stage="generating")

    assert tracker.sweep(max_age_seconds=3600) == 0
    assert tracker.sweep(max_age_seconds=-1) == 1
    assert tracker.get("a") is None


def test_status_stream_reports_live_progress(client):
    from backend.utils.generation_progress import get_generation_progress_tracker

    session_local = client.app.dependency_overrides[get_db]
    db = next(session_local())
    try:
        _make_generation(db, status="generating")
    finally:
        db.close()

    tracker = get_generation_progress_tracker()
    tracker.update(
        "gen-progress-1",
        percent=42,
        stage="generating",
        chunk_index=3,
        chunk_total=8,
    )

    try:
        with client.stream("GET", "/generate/gen-progress-1/status") as response:
            payload = _first_event(response)
    finally:
        tracker.clear("gen-progress-1")

    assert payload["status"] == "generating"
    assert payload["progress"] == 42
    assert payload["progress_stage"] == "generating"
    assert payload["chunk_index"] == 3
    assert payload["chunk_total"] == 8


def test_status_stream_reports_full_progress_when_done(client):
    session_local = client.app.dependency_overrides[get_db]
    db = next(session_local())
    try:
        _make_generation(db, status="completed")
    finally:
        db.close()

    response = client.get("/generate/gen-progress-1/status")
    payload = json.loads(response.text.split("data: ", 1)[1].split("\n", 1)[0])

    assert payload["status"] == "completed"
    assert payload["progress"] == 100


def test_status_stream_reports_no_progress_for_an_unknown_generation(client):
    response = client.get("/generate/does-not-exist/status")
    payload = json.loads(response.text.split("data: ", 1)[1].split("\n", 1)[0])

    assert payload["status"] == "not_found"
    assert "progress" not in payload


def test_stale_entries_do_not_block_new_updates():
    tracker = GenerationProgressTracker()
    tracker.update("a", percent=50, stage="generating")
    time.sleep(0.01)

    tracker.sweep(max_age_seconds=0.001)
    tracker.update("b", percent=10, stage="generating")

    assert tracker.get("b").percent == 10
