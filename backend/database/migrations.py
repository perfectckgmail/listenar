"""Column-level migrations for the listenar SQLite database.

Why not Alembic?  listenar is a single-user desktop app shipping as a
PyInstaller binary.  Every user has exactly one SQLite file.  Alembic's
strengths -- migration tracking across environments, rollback, team
coordination -- don't apply here and would add bundling complexity
(alembic.ini, env.py, versions/ directory all need to survive
PyInstaller).  The column-existence checks below are idempotent, run in
<50 ms on startup, and have worked reliably across 12 schema changes.
If the project ever moves to a server-based deployment or Postgres, this
decision should be revisited.

Adding a new migration:
    1. Append a new ``_migrate_*`` helper at the bottom of this file.
    2. Call it from ``run_migrations()`` in the appropriate spot.
    3. The helper should check column/table existence before acting
       (idempotent) and print a short message when it does real work.
"""

import json
import logging
import sqlite3

from sqlalchemy import inspect, text

from ..utils.capture_chords import (
    default_capture_snippet_chord,
    default_push_to_talk_chord,
    default_toggle_to_talk_chord,
)

logger = logging.getLogger(__name__)


def run_migrations(engine) -> None:
    """Run all schema migrations.  Safe to call on every startup."""
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())

    _migrate_story_items(engine, inspector, tables)
    _migrate_profiles(engine, inspector, tables)
    _migrate_generations(engine, inspector, tables)
    _migrate_effect_presets(engine, inspector, tables)
    _migrate_generation_versions(engine, inspector, tables)
    _migrate_capture_settings(engine, inspector, tables)
    _migrate_captures(engine, inspector, tables)
    _migrate_mcp_bindings(engine, inspector, tables)
    _migrate_documents(engine, inspector, tables)
    _migrate_snippets(engine, inspector, tables)
    _migrate_autoplay_default(engine, inspector, tables)
    _normalize_storage_paths(engine, tables)
    _migrate_add_indexes(engine, tables)


# -- helpers ---------------------------------------------------------------

def _get_columns(inspector, table: str) -> set[str]:
    return {col["name"] for col in inspector.get_columns(table)}


def _add_column(engine, table: str, column_sql: str, label: str) -> None:
    """Add a column if it doesn't already exist."""
    with engine.connect() as conn:
        conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {column_sql}"))
        conn.commit()
    logger.info("Added %s column to %s", label, table)


# -- per-table migrations --------------------------------------------------

def _migrate_story_items(engine, inspector, tables: set[str]) -> None:
    if "story_items" not in tables:
        return

    columns = _get_columns(inspector, "story_items")

    # Replace position-based ordering with absolute timecodes
    if "position" in columns:
        logger.info("Migrating story_items: removing position column, using start_time_ms")
        with engine.connect() as conn:
            if "start_time_ms" not in columns:
                conn.execute(text(
                    "ALTER TABLE story_items ADD COLUMN start_time_ms INTEGER DEFAULT 0"
                ))
                result = conn.execute(text("""
                    SELECT si.id, si.story_id, si.position, g.duration
                    FROM story_items si
                    JOIN generations g ON si.generation_id = g.id
                    ORDER BY si.story_id, si.position
                """))
                current_story_id = None
                current_time_ms = 0
                for item_id, story_id, _position, duration in result.fetchall():
                    if story_id != current_story_id:
                        current_story_id = story_id
                        current_time_ms = 0
                    conn.execute(
                        text("UPDATE story_items SET start_time_ms = :time WHERE id = :id"),
                        {"time": current_time_ms, "id": item_id},
                    )
                    current_time_ms += int((duration or 0) * 1000) + 200
                conn.commit()

            # Recreate table without the position column (SQLite lacks DROP COLUMN)
            conn.execute(text("""
                CREATE TABLE story_items_new (
                    id VARCHAR PRIMARY KEY,
                    story_id VARCHAR NOT NULL,
                    generation_id VARCHAR NOT NULL,
                    start_time_ms INTEGER NOT NULL DEFAULT 0,
                    track INTEGER NOT NULL DEFAULT 0,
                    trim_start_ms INTEGER NOT NULL DEFAULT 0,
                    trim_end_ms INTEGER NOT NULL DEFAULT 0,
                    version_id VARCHAR,
                    created_at DATETIME,
                    FOREIGN KEY (story_id) REFERENCES stories(id),
                    FOREIGN KEY (generation_id) REFERENCES generations(id)
                )
            """))
            conn.execute(text("""
                INSERT INTO story_items_new (id, story_id, generation_id, start_time_ms, track, trim_start_ms, trim_end_ms, version_id, created_at)
                SELECT id, story_id, generation_id, start_time_ms,
                    COALESCE(track, 0), COALESCE(trim_start_ms, 0), COALESCE(trim_end_ms, 0), version_id, created_at
                FROM story_items
            """))
            conn.execute(text("DROP TABLE story_items"))
            conn.execute(text("ALTER TABLE story_items_new RENAME TO story_items"))
            conn.commit()

        # Re-read after table recreation
        columns = _get_columns(inspector, "story_items")

    if "track" not in columns:
        _add_column(engine, "story_items", "track INTEGER NOT NULL DEFAULT 0", "track")
    # Re-read so subsequent checks see new columns
    columns = _get_columns(inspector, "story_items")
    if "trim_start_ms" not in columns:
        _add_column(engine, "story_items", "trim_start_ms INTEGER NOT NULL DEFAULT 0", "trim_start_ms")
    if "trim_end_ms" not in columns:
        _add_column(engine, "story_items", "trim_end_ms INTEGER NOT NULL DEFAULT 0", "trim_end_ms")
    if "version_id" not in columns:
        _add_column(engine, "story_items", "version_id VARCHAR", "version_id")
    if "volume" not in columns:
        _add_column(engine, "story_items", "volume FLOAT NOT NULL DEFAULT 1.0", "volume")


def _migrate_profiles(engine, inspector, tables: set[str]) -> None:
    if "profiles" not in tables:
        return
    columns = _get_columns(inspector, "profiles")
    if "avatar_path" not in columns:
        _add_column(engine, "profiles", "avatar_path VARCHAR", "avatar_path")
    if "effects_chain" not in columns:
        _add_column(engine, "profiles", "effects_chain TEXT", "effects_chain")
    # Voice type system — v0.3.x
    if "voice_type" not in columns:
        _add_column(engine, "profiles", "voice_type VARCHAR DEFAULT 'cloned'", "voice_type")
    if "preset_engine" not in columns:
        _add_column(engine, "profiles", "preset_engine VARCHAR", "preset_engine")
    if "preset_voice_id" not in columns:
        _add_column(engine, "profiles", "preset_voice_id VARCHAR", "preset_voice_id")
    if "design_prompt" not in columns:
        _add_column(engine, "profiles", "design_prompt TEXT", "design_prompt")
    if "default_engine" not in columns:
        _add_column(engine, "profiles", "default_engine VARCHAR", "default_engine")
    if "personality" not in columns:
        _add_column(engine, "profiles", "personality TEXT", "personality")


def _migrate_generations(engine, inspector, tables: set[str]) -> None:
    if "generations" not in tables:
        return
    columns = _get_columns(inspector, "generations")
    if "status" not in columns:
        _add_column(engine, "generations", "status VARCHAR DEFAULT 'completed'", "status")
    if "error" not in columns:
        _add_column(engine, "generations", "error TEXT", "error")
    if "engine" not in columns:
        _add_column(engine, "generations", "engine VARCHAR DEFAULT 'qwen'", "engine")
    # Re-read after engine column (variable name shadows outer scope in old code)
    columns = _get_columns(inspector, "generations")
    if "model_size" not in columns:
        _add_column(engine, "generations", "model_size VARCHAR", "model_size")
    if "is_favorited" not in columns:
        _add_column(engine, "generations", "is_favorited BOOLEAN DEFAULT 0", "is_favorited")
    if "source" not in columns:
        _add_column(
            engine,
            "generations",
            "source VARCHAR NOT NULL DEFAULT 'manual'",
            "source",
        )
    if "translated_from" not in columns:
        _add_column(engine, "generations", "translated_from VARCHAR", "translated_from")
    if "original_text" not in columns:
        _add_column(engine, "generations", "original_text TEXT", "original_text")


def _migrate_effect_presets(engine, inspector, tables: set[str]) -> None:
    if "effect_presets" not in tables:
        return
    columns = _get_columns(inspector, "effect_presets")
    if "sort_order" not in columns:
        _add_column(engine, "effect_presets", "sort_order INTEGER DEFAULT 100", "sort_order")


def _migrate_generation_versions(engine, inspector, tables: set[str]) -> None:
    if "generation_versions" not in tables:
        return
    columns = _get_columns(inspector, "generation_versions")
    if "source_version_id" not in columns:
        _add_column(engine, "generation_versions", "source_version_id VARCHAR", "source_version_id")


def _migrate_captures(engine, inspector, tables: set[str]) -> None:
    """Bring the ``captures`` table up to the current column set."""
    if "captures" not in tables:
        return
    columns = _get_columns(inspector, "captures")
    if "transcript_translated" not in columns:
        _add_column(engine, "captures", "transcript_translated TEXT", "transcript_translated")
    if "translation_model" not in columns:
        _add_column(engine, "captures", "translation_model VARCHAR", "translation_model")
    if "translation_source" not in columns:
        _add_column(engine, "captures", "translation_source VARCHAR", "translation_source")
    if "translation_target" not in columns:
        _add_column(engine, "captures", "translation_target VARCHAR", "translation_target")


def _migrate_capture_settings(engine, inspector, tables: set[str]) -> None:
    if "capture_settings" not in tables:
        return
    columns = _get_columns(inspector, "capture_settings")
    push_default = json.dumps(default_push_to_talk_chord())
    toggle_default = json.dumps(default_toggle_to_talk_chord())
    if "allow_auto_paste" not in columns:
        _add_column(
            engine,
            "capture_settings",
            "allow_auto_paste BOOLEAN NOT NULL DEFAULT 1",
            "allow_auto_paste",
        )
    if "default_playback_voice_id" not in columns:
        _add_column(
            engine,
            "capture_settings",
            "default_playback_voice_id VARCHAR",
            "default_playback_voice_id",
        )
    if "chord_push_to_talk_keys" not in columns:
        _add_column(
            engine,
            "capture_settings",
            f"chord_push_to_talk_keys TEXT NOT NULL DEFAULT '{push_default}'",
            "chord_push_to_talk_keys",
        )
    if "chord_toggle_to_talk_keys" not in columns:
        _add_column(
            engine,
            "capture_settings",
            f"chord_toggle_to_talk_keys TEXT NOT NULL DEFAULT '{toggle_default}'",
            "chord_toggle_to_talk_keys",
        )
    if "hotkey_enabled" not in columns:
        _add_column(
            engine,
            "capture_settings",
            "hotkey_enabled BOOLEAN NOT NULL DEFAULT 0",
            "hotkey_enabled",
        )
    if "chord_capture_snippet_keys" not in columns:
        snippet_default = json.dumps(default_capture_snippet_chord())
        _add_column(
            engine,
            "capture_settings",
            f"chord_capture_snippet_keys TEXT NOT NULL DEFAULT '{snippet_default}'",
            "chord_capture_snippet_keys",
        )
    if "snippet_capture_enabled" not in columns:
        _add_column(
            engine,
            "capture_settings",
            "snippet_capture_enabled BOOLEAN NOT NULL DEFAULT 1",
            "snippet_capture_enabled",
        )
    if "snippet_rewind_seconds" not in columns:
        _add_column(
            engine,
            "capture_settings",
            "snippet_rewind_seconds INTEGER NOT NULL DEFAULT 15",
            "snippet_rewind_seconds",
        )
    if "custom_llm_endpoint" not in columns:
        _add_column(
            engine,
            "capture_settings",
            "custom_llm_endpoint VARCHAR",
            "custom_llm_endpoint",
        )
    if "custom_llm_model" not in columns:
        _add_column(
            engine,
            "capture_settings",
            "custom_llm_model VARCHAR",
            "custom_llm_model",
        )
    if "custom_llm_api_key" not in columns:
        _add_column(
            engine,
            "capture_settings",
            "custom_llm_api_key VARCHAR",
            "custom_llm_api_key",
        )


def _migrate_mcp_bindings(engine, inspector, tables: set[str]) -> None:
    """Drop the legacy ``default_intent`` column and add ``default_personality``.

    The intent tri-state (respond / rewrite / compose) has been collapsed
    to a boolean: when true, ``listenar_speak`` rewrites input through the
    profile's personality LLM before TTS.
    """
    if "mcp_client_bindings" not in tables:
        return
    columns = _get_columns(inspector, "mcp_client_bindings")
    if "default_personality" not in columns:
        _add_column(
            engine,
            "mcp_client_bindings",
            "default_personality BOOLEAN NOT NULL DEFAULT 0",
            "default_personality",
        )
    if "default_intent" in columns:
        if _supports_drop_column(engine):
            with engine.connect() as conn:
                conn.execute(text("ALTER TABLE mcp_client_bindings DROP COLUMN default_intent"))
                conn.commit()
            logger.info("Dropped legacy default_intent column from mcp_client_bindings")
        else:
            # ALTER TABLE … DROP COLUMN on SQLite requires 3.35+ (Mar
            # 2021). Production PyInstaller builds bundle Python 3.12
            # which links to SQLite 3.40+; this branch only fires for
            # dev environments running the backend directly against an
            # old system SQLite (Ubuntu 20.04 = 3.31, Debian 11 = 3.34).
            # Leaving the unused column in place is harmless — the ORM
            # only maps declared columns, so a stray one does no work
            # and gets no reads or writes.
            logger.warning(
                "SQLite %s too old to DROP COLUMN (need 3.35+); leaving unused default_intent column on mcp_client_bindings in place.",
                sqlite3.sqlite_version,
            )


def _migrate_documents(engine, inspector, tables: set[str]) -> None:
    """Bring the ``documents`` table up to the current column set.

    New installs get the table from ``Base.metadata.create_all``; this only
    matters for databases created before a column existed.
    """
    if "documents" not in tables:
        return
    columns = _get_columns(inspector, "documents")
    if "profile_id" not in columns:
        _add_column(engine, "documents", "profile_id VARCHAR", "profile_id")
    if "rate" not in columns:
        _add_column(engine, "documents", "rate FLOAT", "rate")
    if "pitch" not in columns:
        _add_column(engine, "documents", "pitch FLOAT", "pitch")
    if "volume" not in columns:
        _add_column(engine, "documents", "volume FLOAT", "volume")
    if "customized" not in columns:
        _add_column(engine, "documents", "customized BOOLEAN NOT NULL DEFAULT 0", "customized")
    if "total_duration_ms" not in columns:
        _add_column(engine, "documents", "total_duration_ms INTEGER NOT NULL DEFAULT 0", "total_duration_ms")


def _migrate_snippets(engine, inspector, tables: set[str]) -> None:
    """Bring the ``snippets`` table up to the current column set."""
    if "snippets" not in tables:
        return
    columns = _get_columns(inspector, "snippets")
    if "voice_profile" not in columns:
        _add_column(engine, "snippets", "voice_profile VARCHAR", "voice_profile")
    if "rate" not in columns:
        _add_column(engine, "snippets", "rate FLOAT", "rate")
    if "doc_id" not in columns:
        _add_column(engine, "snippets", "doc_id VARCHAR", "doc_id")
    if "start_sentence" not in columns:
        _add_column(engine, "snippets", "start_sentence INTEGER NOT NULL DEFAULT 0", "start_sentence")
    if "end_sentence" not in columns:
        _add_column(engine, "snippets", "end_sentence INTEGER NOT NULL DEFAULT 0", "end_sentence")


def _supports_drop_column(engine) -> bool:
    """Whether ``ALTER TABLE … DROP COLUMN`` is supported by the dialect +
    runtime. Non-SQLite dialects (Postgres, MySQL) have supported it for
    decades; SQLite only gained the feature in 3.35."""
    if engine.dialect.name != "sqlite":
        return True
    return tuple(int(p) for p in sqlite3.sqlite_version.split(".")[:3]) >= (3, 35, 0)


def _migrate_autoplay_default(engine, inspector, tables: set[str]) -> None:
    """Turn autoplay off once, for the installs that never chose a default.

    Autoplay used to ship switched on, and every install that has opened the
    app since carries that value in its settings row.  The default is off
    now, so the stored value has to follow — but only once: a user who turns
    autoplay back on has made a choice, and the migration must not take it
    away on the next start.

    The marker column records that the switch already happened for this
    database, so the migration is idempotent and stays out of the way.

    ``services.settings._get_or_create_generation_row`` creates new rows with
    the marker already set: a row that appears after this migration ran never
    carried the old default, and treating it as pending would switch off a
    choice the user makes later.
    """
    if "generation_settings" not in tables:
        return

    columns = _get_columns(inspector, "generation_settings")
    if "autoplay_default_applied" not in columns:
        _add_column(
            engine,
            "generation_settings",
            "autoplay_default_applied BOOLEAN NOT NULL DEFAULT 0",
            "autoplay_default_applied",
        )

    with engine.connect() as conn:
        pending = (
            conn.execute(
                text(
                    "SELECT COUNT(*) FROM generation_settings "
                    "WHERE autoplay_default_applied = 0 AND autoplay_on_generate = 1"
                )
            ).scalar()
            or 0
        )
        if pending:
            conn.execute(
                text(
                    "UPDATE generation_settings SET autoplay_on_generate = 0 "
                    "WHERE autoplay_default_applied = 0"
                )
            )
        # Mark the database as handled either way, so the next start has
        # nothing left to do.
        conn.execute(text("UPDATE generation_settings SET autoplay_default_applied = 1"))
        conn.commit()

    if pending:
        logger.info("Turned autoplay off for %d generation settings row(s)", pending)


def _migrate_add_indexes(engine, tables: set[str]) -> None:
    """Create missing indexes on high-traffic foreign keys and sort columns.

    SQLite silently ignores ``CREATE INDEX IF NOT EXISTS``, so this is
    safe to run on every startup regardless of whether the index already
    exists.  New installs get the indexes from ``Base.metadata.create_all``
    (via the ``index=True`` column flags); this migration brings existing
    databases into parity without dropping or recreating any data.
    """
    indexes = [
        # generations — filtered by profile, ordered/filtered by date, filtered by status
        ("ix_generations_profile_id", "generations", "profile_id"),
        ("ix_generations_created_at", "generations", "created_at"),
        ("ix_generations_status", "generations", "status"),
        # story_items — every story lookup filters by story_id; join on generation_id
        ("ix_story_items_story_id", "story_items", "story_id"),
        ("ix_story_items_generation_id", "story_items", "generation_id"),
        # generation_versions — always filtered/joined on generation_id
        ("ix_generation_versions_generation_id", "generation_versions", "generation_id"),
        # profile_samples — loaded per-profile on every voice prompt build
        ("ix_profile_samples_profile_id", "profile_samples", "profile_id"),
        # captures — ordered by date in list view
        ("ix_captures_created_at", "captures", "created_at"),
        # channel_device_mappings — looked up per channel
        ("ix_channel_device_mappings_channel_id", "channel_device_mappings", "channel_id"),
        # documents — the history list is ordered by last opened
        ("ix_documents_last_opened_at", "documents", "last_opened_at"),
        # snippets — grouped by the document they came from, ordered by date
        ("ix_snippets_doc_id", "snippets", "doc_id"),
        ("ix_snippets_created_at", "snippets", "created_at"),
    ]

    with engine.connect() as conn:
        existing = {
            row[0]
            for row in conn.execute(text("SELECT name FROM sqlite_master WHERE type = 'index'"))
        }
        created = []
        for index_name, table, column in indexes:
            if table not in tables or index_name in existing:
                continue
            conn.execute(
                text(
                    f"CREATE INDEX IF NOT EXISTS {index_name}"
                    f" ON {table} ({column})"
                )
            )
            created.append(index_name)
        conn.commit()

    if created:
        logger.info("Created %d missing index(es): %s", len(created), ", ".join(created))


def _normalize_storage_paths(engine, tables: set[str]) -> None:
    """Normalize stored file paths to be relative to the configured data dir."""
    from pathlib import Path

    from ..config import get_data_dir, to_storage_path, resolve_storage_path

    data_dir = get_data_dir()

    path_columns = [
        ("generations", "audio_path"),
        ("generation_versions", "audio_path"),
        ("profile_samples", "audio_path"),
        ("profiles", "avatar_path"),
        ("snippets", "file_path"),
    ]

    total_fixed = 0
    with engine.connect() as conn:
        for table, column in path_columns:
            if table not in tables:
                continue
            rows = conn.execute(
                text(f"SELECT id, {column} FROM {table} WHERE {column} IS NOT NULL")
            ).fetchall()
            for row_id, path_val in rows:
                if not path_val:
                    continue
                p = Path(path_val)
                resolved = resolve_storage_path(p)
                if resolved is None:
                    continue

                normalized = to_storage_path(resolved)

                if normalized != path_val:
                    conn.execute(
                        text(f"UPDATE {table} SET {column} = :path WHERE id = :id"),
                        {"path": normalized, "id": row_id},
                    )
                    total_fixed += 1
        if total_fixed > 0:
            conn.commit()
            logger.info("Normalized %d stored file paths", total_fixed)
