"""Tests for the migration that switches the autoplay default off."""

import pytest
from sqlalchemy import create_engine, inspect, text

from backend.database.migrations import run_migrations


def _legacy_engine(tmp_path):
    """A database that looks like an install from before the switch."""
    engine = create_engine(
        f"sqlite:///{tmp_path / 'test.db'}", connect_args={"check_same_thread": False}
    )
    with engine.connect() as conn:
        conn.execute(
            text(
                "CREATE TABLE generation_settings ("
                "id INTEGER PRIMARY KEY, "
                "max_chunk_chars INTEGER NOT NULL DEFAULT 800, "
                "crossfade_ms INTEGER NOT NULL DEFAULT 50, "
                "normalize_audio BOOLEAN NOT NULL DEFAULT 1, "
                "autoplay_on_generate BOOLEAN NOT NULL DEFAULT 1, "
                "updated_at DATETIME"
                ")"
            )
        )
        conn.execute(
            text(
                "INSERT INTO generation_settings "
                "(id, max_chunk_chars, crossfade_ms, normalize_audio, autoplay_on_generate) "
                "VALUES (1, 800, 50, 1, 1)"
            )
        )
        conn.commit()
    return engine


def _autoplay(engine):
    with engine.connect() as conn:
        return conn.execute(
            text("SELECT autoplay_on_generate FROM generation_settings WHERE id = 1")
        ).scalar()


def _marker(engine):
    with engine.connect() as conn:
        return conn.execute(
            text("SELECT autoplay_default_applied FROM generation_settings WHERE id = 1")
        ).scalar()


class TestAutoplayDefaultMigration:
    def test_the_stored_default_follows_the_new_default(self, tmp_path):
        """An install that never chose gets the new default."""
        engine = _legacy_engine(tmp_path)

        run_migrations(engine)

        assert _autoplay(engine) == 0
        assert _marker(engine) == 1

    def test_a_later_choice_is_left_alone(self, tmp_path):
        """Turning autoplay back on must survive the next start."""
        engine = _legacy_engine(tmp_path)

        run_migrations(engine)
        with engine.connect() as conn:
            conn.execute(text("UPDATE generation_settings SET autoplay_on_generate = 1"))
            conn.commit()

        run_migrations(engine)

        assert _autoplay(engine) == 1

    def test_the_marker_column_is_added(self, tmp_path):
        """The column that records the switch arrives with the migration."""
        engine = _legacy_engine(tmp_path)

        run_migrations(engine)

        columns = {col["name"] for col in inspect(engine).get_columns("generation_settings")}
        assert "autoplay_default_applied" in columns

    def test_a_database_without_the_table_is_left_alone(self, tmp_path):
        """A fresh install has no settings row yet, and that is fine."""
        engine = create_engine(
            f"sqlite:///{tmp_path / 'empty.db'}", connect_args={"check_same_thread": False}
        )

        run_migrations(engine)

        assert "generation_settings" not in inspect(engine).get_table_names()


@pytest.mark.parametrize("autoplay", [0, 1])
def test_the_new_default_is_off(tmp_path, autoplay):
    """A row that already sits at the new default is left as it is."""
    engine = create_engine(
        f"sqlite:///{tmp_path / 'row.db'}", connect_args={"check_same_thread": False}
    )
    with engine.connect() as conn:
        conn.execute(
            text(
                "CREATE TABLE generation_settings ("
                "id INTEGER PRIMARY KEY, "
                "max_chunk_chars INTEGER NOT NULL DEFAULT 800, "
                "crossfade_ms INTEGER NOT NULL DEFAULT 50, "
                "normalize_audio BOOLEAN NOT NULL DEFAULT 1, "
                "autoplay_on_generate BOOLEAN NOT NULL DEFAULT 1, "
                "updated_at DATETIME"
                ")"
            )
        )
        conn.execute(
            text(
                "INSERT INTO generation_settings "
                "(id, max_chunk_chars, crossfade_ms, normalize_audio, autoplay_on_generate) "
                "VALUES (1, 800, 50, 1, :autoplay)"
            ),
            {"autoplay": autoplay},
        )
        conn.commit()

    run_migrations(engine)

    assert _autoplay(engine) == 0
