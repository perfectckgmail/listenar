"""Post-migration data seeding and backfills."""

import json
import logging
import uuid

from .. import config

logger = logging.getLogger(__name__)

# Voices a fresh installation can read with, before the user has recorded
# anything. The reader refuses to synthesize while no profile exists, and
# asking someone to record their own voice before they can hear a single
# sentence is a dead end -- especially for someone who just received the
# app. Both are built-in Kokoro presets: about 300 MB of weights, no
# reference audio, and they cover the two languages the reader targets.
DEFAULT_READER_PROFILES = (
    {
        "name": "Emma (英语)",
        "description": "Kokoro 内置英语女声, 开箱即用, 无需录音",
        "language": "en",
        "preset_engine": "kokoro",
        "preset_voice_id": "bf_emma",
    },
    {
        "name": "晓晓 (中文)",
        "description": "Kokoro 内置中文女声, 开箱即用, 无需录音",
        "language": "zh",
        "preset_engine": "kokoro",
        "preset_voice_id": "zf_xiaoxiao",
    },
)


def seed_default_reader_profiles(session_local, voice_profile) -> int:
    """Give a fresh installation something to read with.

    The reader picks the oldest cloned voice when a request does not name
    one, so a cloned voice still wins once the user records their own; the
    seeded presets only fill the gap until then.

    Args:
        session_local: The session factory.
        voice_profile: The profile model.

    Returns:
        How many profiles were created.
    """
    db = session_local()
    try:
        created = 0
        for spec in DEFAULT_READER_PROFILES:
            existing = db.query(voice_profile).filter_by(name=spec["name"]).first()
            if existing is not None:
                continue
            db.add(
                voice_profile(
                    id=str(uuid.uuid4()),
                    name=spec["name"],
                    description=spec["description"],
                    language=spec["language"],
                    voice_type="preset",
                    preset_engine=spec["preset_engine"],
                    preset_voice_id=spec["preset_voice_id"],
                    default_engine=spec["preset_engine"],
                )
            )
            created += 1

        if created:
            db.commit()
            logger.info("Seeded %d default reader voice profiles", created)
        return created
    finally:
        db.close()


def backfill_generation_versions(SessionLocal, Generation, GenerationVersion) -> None:
    """Create 'clean' version entries for generations that predate the versions feature."""
    db = SessionLocal()
    try:
        existing_version_gen_ids = {
            row[0] for row in db.query(GenerationVersion.generation_id).all()
        }
        generations = db.query(Generation).filter(
            Generation.status == "completed",
            Generation.audio_path.isnot(None),
            Generation.audio_path != "",
        ).all()

        count = 0
        for gen in generations:
            if gen.id in existing_version_gen_ids:
                continue
            resolved_audio_path = config.resolve_storage_path(gen.audio_path)
            if resolved_audio_path is None or not resolved_audio_path.exists():
                continue
            version = GenerationVersion(
                id=str(uuid.uuid4()),
                generation_id=gen.id,
                label="clean",
                audio_path=gen.audio_path,
                effects_chain=None,
                is_default=True,
            )
            db.add(version)
            count += 1

        if count > 0:
            db.commit()
            logger.info("Backfilled %d generation version entries", count)
    finally:
        db.close()


def seed_builtin_presets(SessionLocal, EffectPreset) -> None:
    """Ensure built-in effect presets exist in the database."""
    from ..utils.effects import BUILTIN_PRESETS

    db = SessionLocal()
    try:
        for idx, (_key, preset_data) in enumerate(BUILTIN_PRESETS.items()):
            sort_order = preset_data.get("sort_order", idx)
            existing = db.query(EffectPreset).filter_by(name=preset_data["name"]).first()
            if not existing:
                preset = EffectPreset(
                    id=str(uuid.uuid4()),
                    name=preset_data["name"],
                    description=preset_data.get("description"),
                    effects_chain=json.dumps(preset_data["effects_chain"]),
                    is_builtin=True,
                    sort_order=sort_order,
                )
                db.add(preset)
            elif existing.sort_order != sort_order:
                existing.sort_order = sort_order
        db.commit()
    finally:
        db.close()
