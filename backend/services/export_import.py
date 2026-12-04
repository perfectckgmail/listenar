"""Voice profile and generation export/import.

Handles exporting profiles to ZIP archives and importing them back.
Also handles exporting individual generations.
"""

import io
import json
import logging
import shutil
import tempfile
import uuid
import zipfile
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy.orm import Session

from .. import config
from ..database import (
    Generation as DBGeneration,
    GenerationVersion as DBGenerationVersion,
    ProfileSample as DBProfileSample,
    VoiceProfile as DBVoiceProfile,
)
from ..models import VoiceProfileCreate, VoiceProfileResponse
from .profiles import add_profile_sample, create_profile, get_profile, upload_avatar

logger = logging.getLogger(__name__)

# The manifest of a voice archive.  Version 1.0 carried the name, the
# description and the language only.  1.1 adds the voice type and the
# metadata that describes it, so a preset or a designed voice survives the
# trip to the other machine as well.
MANIFEST_VERSION = "1.1"
SUPPORTED_MANIFEST_VERSIONS = ("1.0", "1.1")

# The longest name the profile form accepts, and therefore the longest one an
# archive can carry.  A uniqueness suffix has to fit inside it.
MAX_PROFILE_NAME_LENGTH = 100

# What an archive may expand to.  A 100 MB upload can decompress to many
# gigabytes, and zipfile.read() would happily allocate all of it.
MAX_ARCHIVE_MEMBER_BYTES = 512 * 1024 * 1024  # 512 MB per member
MAX_ARCHIVE_TOTAL_BYTES = 2 * 1024 * 1024 * 1024  # 2 GB in total
MAX_ARCHIVE_MEMBERS = 500

# The languages a profile may declare.  Anything else in an archive is
# dropped rather than rejected, because a single odd language should not
# cost the user the reference audio that travels with it.
PROFILE_LANGUAGES = {
    "auto",
    "zh",
    "en",
    "ja",
    "ko",
    "de",
    "fr",
    "ru",
    "pt",
    "es",
    "it",
    "he",
    "ar",
    "da",
    "el",
    "fi",
    "hi",
    "ms",
    "nl",
    "no",
    "pl",
    "sv",
    "sw",
    "tr",
}


def _get_unique_profile_name(name: str, db: Session) -> str:
    """
    Get a unique profile name by appending a number if needed.

    The result never exceeds :data:`MAX_PROFILE_NAME_LENGTH`, so the suffix
    has to be carved out of the base name rather than appended to it -- a
    100-character name would otherwise be truncated back to itself and the
    import would fail on the duplicate.

    Args:
        name: Original profile name
        db: Database session

    Returns:
        Unique profile name
    """
    base = name[:MAX_PROFILE_NAME_LENGTH]
    candidate = base
    counter = 1

    while db.query(DBVoiceProfile).filter_by(name=candidate).first():
        suffix = f" ({counter})"
        candidate = f"{base[: MAX_PROFILE_NAME_LENGTH - len(suffix)]}{suffix}"
        counter += 1

    return candidate


async def _create_with_fallbacks(payload: VoiceProfileCreate, db: Session) -> VoiceProfileResponse:
    """Create the imported profile, relaxing what the target machine may reject.

    An archive can come from a machine that knows more than this one: an
    engine this build has never heard of, or a preset voice a newer engine
    added.  The voice itself is still worth keeping, so each failure is
    retried with one less constraint, and the last attempt accepts a preset
    voice id this build does not list.

    Args:
        payload: The profile the archive describes.
        db: Database session.

    Returns:
        The created profile.

    Raises:
        ValueError: When even the most relaxed attempt is rejected.
    """
    try:
        return await create_profile(payload, db)
    except ValueError:
        if not payload.default_engine:
            raise

    relaxed = payload.model_copy(update={"default_engine": None})
    try:
        return await create_profile(relaxed, db)
    except ValueError:
        pass

    return await create_profile(relaxed, db, allow_unknown_preset_voice=True)


def _profile_manifest(profile: DBVoiceProfile) -> dict:
    """
    Collect everything a profile carries into a manifest entry.

    Args:
        profile: Profile row

    Returns:
        Manifest entry for the profile
    """
    effects_chain = None
    if profile.effects_chain:
        try:
            effects_chain = json.loads(profile.effects_chain)
        except (json.JSONDecodeError, TypeError):
            effects_chain = None

    return {
        "name": profile.name,
        "description": profile.description,
        "language": profile.language,
        "voice_type": getattr(profile, "voice_type", None) or "cloned",
        "preset_engine": profile.preset_engine,
        "preset_voice_id": profile.preset_voice_id,
        "design_prompt": profile.design_prompt,
        "default_engine": profile.default_engine,
        "personality": profile.personality,
        "effects_chain": effects_chain,
    }


def export_profile_to_zip(profile_id: str, db: Session) -> bytes:
    """
    Export a voice profile to a ZIP archive.

    A cloned voice is made of its reference audio, so it needs at least one
    sample.  A preset or a designed voice is described by its metadata
    alone and travels without any audio.

    Args:
        profile_id: Profile ID to export
        db: Database session

    Returns:
        ZIP file contents as bytes

    Raises:
        ValueError: If profile not found or a cloned profile has no samples
    """
    profile = db.query(DBVoiceProfile).filter_by(id=profile_id).first()
    if not profile:
        raise ValueError(f"Profile {profile_id} not found")

    voice_type = getattr(profile, "voice_type", None) or "cloned"
    samples = db.query(DBProfileSample).filter_by(profile_id=profile_id).all()
    if voice_type == "cloned" and not samples:
        raise ValueError("This voice has no reference audio yet, so there is nothing to export")

    zip_buffer = io.BytesIO()

    with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zip_file:
        has_avatar = False
        if profile.avatar_path:
            avatar_path = config.resolve_storage_path(profile.avatar_path)
            if avatar_path is not None and avatar_path.exists():
                has_avatar = True
                zip_file.write(avatar_path, f"avatar{avatar_path.suffix}")

        manifest = {
            "version": MANIFEST_VERSION,
            "profile": _profile_manifest(profile),
            "has_avatar": has_avatar,
            "sample_count": len(samples),
        }
        zip_file.writestr("manifest.json", json.dumps(manifest, indent=2, ensure_ascii=False))

        samples_data = {}
        for sample in samples:
            audio_path = config.resolve_storage_path(sample.audio_path)
            if audio_path is None or not audio_path.exists():
                raise ValueError(f"Audio file not found: {sample.audio_path}")

            filename = audio_path.name
            zip_file.write(audio_path, f"samples/{filename}")
            samples_data[filename] = sample.reference_text

        zip_file.writestr("samples.json", json.dumps(samples_data, indent=2, ensure_ascii=False))

    zip_buffer.seek(0)
    return zip_buffer.read()


def _check_archive(zip_file: zipfile.ZipFile) -> None:
    """Refuse an archive that would expand past what the app is willing to hold.

    ``zipfile.read()`` decompresses straight into memory with no ceiling, so a
    small archive can take the whole process down.

    Args:
        zip_file: The open archive.

    Raises:
        ValueError: When the archive has too many members, or declares more
            bytes than the budgets allow.
    """
    infos = zip_file.infolist()
    if len(infos) > MAX_ARCHIVE_MEMBERS:
        raise ValueError(f"Archive holds {len(infos)} files; at most {MAX_ARCHIVE_MEMBERS} are accepted")

    total = 0
    for info in infos:
        if info.file_size > MAX_ARCHIVE_MEMBER_BYTES:
            raise ValueError(
                f"Archive member '{info.filename}' expands to {info.file_size} bytes, "
                f"over the {MAX_ARCHIVE_MEMBER_BYTES} byte limit"
            )
        total += info.file_size
        if total > MAX_ARCHIVE_TOTAL_BYTES:
            raise ValueError(f"Archive expands to more than {MAX_ARCHIVE_TOTAL_BYTES} bytes")


def _read_member(zip_file: zipfile.ZipFile, name: str, *, limit: int = MAX_ARCHIVE_MEMBER_BYTES) -> bytes:
    """Read one archive member, refusing more than *limit* bytes of output.

    The declared size is checked by :func:`_check_archive`; this caps what a
    member that lies about its size can still expand to.

    Args:
        zip_file: The open archive.
        name: The member to read.
        limit: The largest decompressed size accepted.

    Returns:
        The member's bytes.

    Raises:
        ValueError: When the member expands past *limit*.
    """
    chunks: list[bytes] = []
    total = 0
    with zip_file.open(name) as member:
        while chunk := member.read(1024 * 1024):
            total += len(chunk)
            if total > limit:
                raise ValueError(f"Archive member '{name}' expands to more than {limit} bytes")
            chunks.append(chunk)
    return b"".join(chunks)


def _read_manifest(zip_file: zipfile.ZipFile) -> dict:
    """
    Read and validate the manifest of a voice archive.

    Args:
        zip_file: Open archive

    Returns:
        The manifest entry of the profile

    Raises:
        ValueError: If the manifest is missing or malformed
    """
    namelist = zip_file.namelist()
    if "manifest.json" not in namelist:
        raise ValueError("ZIP archive missing manifest.json")

    manifest_data = json.loads(_read_member(zip_file, "manifest.json"))
    if not isinstance(manifest_data, dict):
        raise ValueError("Invalid manifest.json: must be an object")
    if "version" not in manifest_data:
        raise ValueError("Invalid manifest.json: missing version")

    version = str(manifest_data["version"])
    if version not in SUPPORTED_MANIFEST_VERSIONS:
        raise ValueError(f"Unsupported archive version: {version}")

    if "profile" not in manifest_data:
        raise ValueError("Invalid manifest.json: missing profile")

    profile_data = manifest_data["profile"]
    if not isinstance(profile_data, dict):
        raise ValueError("Invalid manifest.json: profile must be an object")

    return profile_data


def _read_samples(zip_file: zipfile.ZipFile) -> dict:
    """
    Read the sample mapping of a voice archive.

    Args:
        zip_file: Open archive

    Returns:
        Mapping of sample filename to reference text

    Raises:
        ValueError: If the mapping is missing or malformed
    """
    if "samples.json" not in zip_file.namelist():
        return {}

    samples_data = json.loads(_read_member(zip_file, "samples.json"))
    if not isinstance(samples_data, dict):
        raise ValueError("Invalid samples.json: must be a dictionary")
    return samples_data


def _build_profile_payload(profile_data: dict, name: str) -> VoiceProfileCreate:
    """
    Turn a manifest entry into a create payload.

    Args:
        profile_data: Manifest entry of the profile
        name: Name to store the profile under

    Returns:
        Payload for creating the profile
    """
    language = profile_data.get("language") or "en"
    if language not in PROFILE_LANGUAGES:
        language = "en"

    voice_type = profile_data.get("voice_type") or "cloned"
    if voice_type not in ("cloned", "preset", "designed"):
        voice_type = "cloned"

    description = profile_data.get("description")
    if description:
        description = description[:500]

    personality = profile_data.get("personality")
    if personality:
        personality = personality[:2000]

    return VoiceProfileCreate(
        name=name[:100],
        description=description,
        language=language,
        voice_type=voice_type,
        preset_engine=profile_data.get("preset_engine"),
        preset_voice_id=profile_data.get("preset_voice_id"),
        design_prompt=profile_data.get("design_prompt"),
        default_engine=profile_data.get("default_engine"),
        personality=personality,
    )


def _drop_failed_import(profile_id: str | None, db: Session) -> None:
    """
    Remove the profile a failed import had already created.

    Args:
        profile_id: Profile to remove, or None when none was created yet
        db: Database session
    """
    if not profile_id:
        return
    _drop_profile(profile_id, db)


def _drop_profile(profile_id: str, db: Session) -> None:
    """
    Remove a profile that was created by a failed import.

    Args:
        profile_id: Profile to remove
        db: Database session
    """
    # A sample that failed halfway through may have left the session holding
    # a pending change.  Dropping it first keeps the deletes below clean.
    db.rollback()
    db.query(DBProfileSample).filter_by(profile_id=profile_id).delete()
    db.query(DBVoiceProfile).filter_by(id=profile_id).delete()
    db.commit()

    profile_dir = config.get_profiles_dir() / profile_id
    if profile_dir.exists():
        shutil.rmtree(profile_dir, ignore_errors=True)


async def import_profile_from_zip(file_bytes: bytes, db: Session) -> VoiceProfileResponse:
    """
    Import a voice profile from a ZIP archive.

    Args:
        file_bytes: ZIP file contents
        db: Database session

    Returns:
        Created profile

    Raises:
        ValueError: If ZIP is invalid or missing required files
    """
    zip_buffer = io.BytesIO(file_bytes)
    created_profile_id = None

    try:
        with zipfile.ZipFile(zip_buffer, "r") as zip_file:
            _check_archive(zip_file)
            profile_data = _read_manifest(zip_file)
            samples_data = _read_samples(zip_file)

            voice_type = profile_data.get("voice_type") or "cloned"
            if voice_type == "cloned" and not samples_data:
                raise ValueError("The archive holds no reference audio, so the voice cannot be imported")

            original_name = profile_data.get("name") or "Imported Profile"
            unique_name = _get_unique_profile_name(original_name, db)
            payload = _build_profile_payload(profile_data, unique_name)

            profile = await _create_with_fallbacks(payload, db)

            created_profile_id = profile.id

            effects_chain = profile_data.get("effects_chain")
            if effects_chain:
                row = db.query(DBVoiceProfile).filter_by(id=profile.id).first()
                if row is not None:
                    row.effects_chain = json.dumps(effects_chain)
                    db.commit()

            avatar_files = [name for name in zip_file.namelist() if name.startswith("avatar.")]
            if avatar_files:
                with tempfile.NamedTemporaryFile(suffix=Path(avatar_files[0]).suffix, delete=False) as tmp:
                    tmp.write(_read_member(zip_file, avatar_files[0]))
                    tmp_path = tmp.name

                try:
                    await upload_avatar(profile.id, tmp_path, db)
                except Exception as exc:
                    # The avatar is a decoration.  A picture that will not
                    # load must not cost the user the voice itself.
                    logger.warning("Could not import the avatar of profile %s: %s", profile.id, exc)
                finally:
                    Path(tmp_path).unlink(missing_ok=True)

            for filename, reference_text in samples_data.items():
                if not filename.endswith(".wav"):
                    raise ValueError(f"Invalid sample filename: {filename} (must be .wav)")

                zip_path = f"samples/{filename}"
                if zip_path not in zip_file.namelist():
                    raise ValueError(f"Sample file not found in ZIP: {zip_path}")

                with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
                    tmp.write(_read_member(zip_file, zip_path))
                    tmp_path = tmp.name

                try:
                    await add_profile_sample(profile.id, tmp_path, reference_text, db)
                finally:
                    Path(tmp_path).unlink(missing_ok=True)

            # The profile that came back from create_profile still carries the
            # counts it had before the samples arrived, so read it again.
            return await get_profile(profile.id, db) or profile

    except zipfile.BadZipFile as exc:
        _drop_failed_import(created_profile_id, db)
        raise ValueError("Invalid ZIP file") from exc
    except json.JSONDecodeError as exc:
        _drop_failed_import(created_profile_id, db)
        raise ValueError(f"Invalid JSON in archive: {exc}") from exc
    except ValueError:
        _drop_failed_import(created_profile_id, db)
        raise
    except Exception as exc:
        _drop_failed_import(created_profile_id, db)
        raise ValueError(f"Error importing profile: {exc!s}") from exc


def export_generation_to_zip(generation_id: str, db: Session) -> bytes:
    """
    Export a generation to a ZIP archive.

    Args:
        generation_id: Generation ID to export
        db: Database session

    Returns:
        ZIP file contents as bytes

    Raises:
        ValueError: If generation not found
    """
    generation = db.query(DBGeneration).filter_by(id=generation_id).first()
    if not generation:
        raise ValueError(f"Generation {generation_id} not found")

    profile = db.query(DBVoiceProfile).filter_by(id=generation.profile_id).first()
    if not profile:
        raise ValueError(f"Profile {generation.profile_id} not found")

    versions = (
        db.query(DBGenerationVersion)
        .filter_by(generation_id=generation_id)
        .order_by(DBGenerationVersion.created_at)
        .all()
    )

    zip_buffer = io.BytesIO()

    with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zip_file:
        version_entries = []
        for version in versions:
            version_path = config.resolve_storage_path(version.audio_path)
            effects_chain = None
            if version.effects_chain:
                effects_chain = json.loads(version.effects_chain)
            version_entries.append({
                "id": version.id,
                "label": version.label,
                "is_default": version.is_default,
                "effects_chain": effects_chain,
                "filename": version_path.name,
            })

        manifest = {
            "version": "1.0",
            "generation": {
                "id": generation.id,
                "text": generation.text,
                "language": generation.language,
                "duration": generation.duration,
                "seed": generation.seed,
                "instruct": generation.instruct,
                "created_at": generation.created_at.isoformat(),
            },
            "profile": {
                "id": profile.id,
                "name": profile.name,
                "description": profile.description,
                "language": profile.language,
            },
            "versions": version_entries,
        }
        zip_file.writestr("manifest.json", json.dumps(manifest, indent=2))

        for version in versions:
            version_path = config.resolve_storage_path(version.audio_path)
            if version_path is not None and version_path.exists():
                zip_file.write(version_path, f"audio/{version_path.name}")

        if not versions:
            audio_path = config.resolve_storage_path(generation.audio_path)
            if audio_path is not None and audio_path.exists():
                zip_file.write(audio_path, f"audio/{audio_path.name}")

    zip_buffer.seek(0)
    return zip_buffer.read()


async def import_generation_from_zip(file_bytes: bytes, db: Session) -> dict:
    """
    Import a generation from a ZIP archive.

    Args:
        file_bytes: ZIP file contents
        db: Database session

    Returns:
        Dictionary with generation ID and profile info

    Raises:
        ValueError: If ZIP is invalid or missing required files
    """
    zip_buffer = io.BytesIO(file_bytes)

    try:
        with zipfile.ZipFile(zip_buffer, "r") as zip_file:
            _check_archive(zip_file)
            namelist = zip_file.namelist()

            if "manifest.json" not in namelist:
                raise ValueError("ZIP archive missing manifest.json")

            manifest_data = json.loads(_read_member(zip_file, "manifest.json"))

            if "version" not in manifest_data:
                raise ValueError("Invalid manifest.json: missing version")

            if "generation" not in manifest_data:
                raise ValueError("Invalid manifest.json: missing generation data")

            generation_data = manifest_data["generation"]
            profile_data = manifest_data.get("profile", {})

            for field in ("text", "language", "duration"):
                if field not in generation_data:
                    raise ValueError(f"Invalid manifest.json: missing generation.{field}")

            audio_files = [name for name in namelist if name.startswith("audio/") and name.endswith(".wav")]
            if not audio_files:
                raise ValueError("No audio file found in ZIP archive")

            audio_file_path = audio_files[0]

            profile_id = None
            profile_name = profile_data.get("name", "Unknown Profile")

            if profile_name and profile_name != "Unknown Profile":
                existing_profile = db.query(DBVoiceProfile).filter_by(name=profile_name).first()
                if existing_profile:
                    profile_id = existing_profile.id

            if not profile_id:
                any_profile = db.query(DBVoiceProfile).first()
                if any_profile:
                    profile_id = any_profile.id
                    profile_name = any_profile.name
                else:
                    raise ValueError("No voice profiles found. Please create a profile before importing generations.")

            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
                tmp.write(_read_member(zip_file, audio_file_path))
                tmp_path = tmp.name

            try:
                generations_dir = config.get_generations_dir()
                generations_dir.mkdir(parents=True, exist_ok=True)

                new_generation_id = str(uuid.uuid4())
                audio_dest = generations_dir / f"{new_generation_id}.wav"
                shutil.copy(tmp_path, audio_dest)

                db_generation = DBGeneration(
                    id=new_generation_id,
                    profile_id=profile_id,
                    text=generation_data["text"],
                    language=generation_data["language"],
                    audio_path=config.to_storage_path(audio_dest),
                    duration=generation_data["duration"],
                    seed=generation_data.get("seed"),
                    instruct=generation_data.get("instruct"),
                    created_at=datetime.now(UTC),
                )

                db.add(db_generation)
                db.commit()
                db.refresh(db_generation)

                return {
                    "id": db_generation.id,
                    "profile_id": profile_id,
                    "profile_name": profile_name,
                    "text": db_generation.text,
                    "message": f"Generation imported successfully (assigned to profile: {profile_name})",
                }

            finally:
                Path(tmp_path).unlink(missing_ok=True)

    except zipfile.BadZipFile as exc:
        raise ValueError("Invalid ZIP file") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON in archive: {exc}") from exc
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError(f"Error importing generation: {exc!s}") from exc
