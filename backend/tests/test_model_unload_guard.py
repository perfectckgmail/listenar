"""Tests for the guard that refuses to release a model a generation still needs."""

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend import database
from backend.backends import ModelInUseError, ensure_engine_idle
from backend.database import Base, Generation as DBGeneration
from backend.utils.tasks import get_task_manager


@pytest.fixture
def session_factory(monkeypatch, tmp_path):
    """Point ``get_db`` at a throwaway database for the duration of one test."""
    engine = create_engine(
        f"sqlite:///{tmp_path / 'test.db'}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(bind=engine)
    sessions = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    def override_get_db():
        session = sessions()
        try:
            yield session
        finally:
            session.close()

    monkeypatch.setattr(database, "get_db", override_get_db)
    return sessions


def _start_generation(session, *, engine, status="generating"):
    """Register a generation the task manager knows about, and its row."""
    session.add(
        DBGeneration(
            id="gen-1",
            profile_id="profile-1",
            text="你好，世界。",
            language="zh",
            status=status,
            engine=engine,
        )
    )
    session.commit()
    get_task_manager().start_generation("gen-1", "profile-1", "你好，世界。")


@pytest.fixture(autouse=True)
def _clear_tasks():
    """Every test starts with an idle task manager."""
    get_task_manager().clear_all()
    yield
    get_task_manager().clear_all()


class TestEngineIdleGuard:
    def test_an_engine_a_generation_is_using_is_refused(self, session_factory):
        session = session_factory()
        try:
            _start_generation(session, engine="kokoro")
        finally:
            session.close()

        with pytest.raises(ModelInUseError, match="being used by a generation"):
            ensure_engine_idle("kokoro", "Kokoro 82M")

    def test_a_queued_generation_also_counts(self, session_factory):
        session = session_factory()
        try:
            _start_generation(session, engine="kokoro", status="loading_model")
        finally:
            session.close()

        with pytest.raises(ModelInUseError):
            ensure_engine_idle("kokoro")

    def test_an_idle_engine_is_allowed(self, session_factory):
        session = session_factory()
        try:
            _start_generation(session, engine="kokoro")
        finally:
            session.close()

        ensure_engine_idle("qwen", "Qwen TTS")

    def test_a_finished_generation_frees_the_engine(self, session_factory):
        session = session_factory()
        try:
            _start_generation(session, engine="kokoro", status="completed")
        finally:
            session.close()
        get_task_manager().complete_generation("gen-1")

        ensure_engine_idle("kokoro")

    def test_an_idle_app_never_touches_the_database(self, monkeypatch):
        def explode():
            raise AssertionError("the guard must not open a session when nothing is generating")

        monkeypatch.setattr(database, "get_db", explode)

        ensure_engine_idle("kokoro")

