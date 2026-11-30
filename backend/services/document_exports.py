"""Background export of a document to an MP3 file.

The reader speaks one chunk at a time and the audio is gone when the tab
closes.  The exporter does the opposite: it speaks the whole document in
the background, writes the result to an MP3 file and keeps the job in a
list, so the reader can watch the progress and download the file when it
is finished.

The job list survives a restart.  Every job is written to a small JSON
file next to its audio; a job that was interrupted by the restart comes
back as failed, because its audio file was never finished.
"""

import asyncio
import json
import logging
import uuid
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from .. import config, models
from ..services import documents, narration, profiles

logger = logging.getLogger(__name__)

STATUS_PENDING = "pending"
STATUS_RUNNING = "running"
STATUS_DONE = "done"
STATUS_FAILED = "failed"
STATUS_CANCELLED = "cancelled"

# libsndfile can only encode these sample rates into MPEG audio.
MP3_SAMPLE_RATES = (8000, 11025, 12000, 16000, 22050, 24000, 32000, 44100, 48000, 64000, 88200, 96000)
FALLBACK_SAMPLE_RATE = 24000


@dataclass
class ExportJob:
    """One background export and how far it has come."""

    id: str
    doc_id: str
    title: str
    status: str = STATUS_PENDING
    completed_chunks: int = 0
    total_chunks: int = 0
    created_at: str = ""
    finished_at: str | None = None
    error: str | None = None
    audio_path: str | None = None
    audio_name: str | None = None
    audio_size: int | None = None
    duration_ms: int | None = None
    profile_id: str | None = None
    engine: str | None = None
    request: dict = field(default_factory=dict)

    @property
    def progress(self) -> float:
        """How far the job has come, from 0 to 1."""
        if self.total_chunks <= 0:
            return 0.0
        return min(1.0, self.completed_chunks / self.total_chunks)


_jobs: dict[str, ExportJob] = {}
_tasks: dict[str, asyncio.Task] = {}


def _now() -> str:
    """The current time as an ISO string."""
    return datetime.now(UTC).isoformat()


def _job_file(job_id: str) -> Path:
    """The file that holds the saved state of one job."""
    return config.get_document_exports_dir() / f"{job_id}.json"


def _audio_file(job_id: str) -> Path:
    """The file that holds the exported audio of one job."""
    return config.get_document_exports_dir() / f"{job_id}.mp3"


def _persist(job: ExportJob) -> None:
    """Write the job to disk so that it survives a restart.

    A job that was deleted while it was still running is not written back:
    the file would otherwise come back at the next start and show up as a
    job that failed for no reason.
    """
    if job.id not in _jobs:
        return
    try:
        _job_file(job.id).write_text(
            json.dumps(asdict(job), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    except OSError as e:
        logger.warning("Could not save export job %s: %s", job.id, e)


def load_jobs() -> None:
    """Read the saved jobs, marking the unfinished ones as failed.

    A job that was running when the server stopped will never finish: the
    process that was speaking it is gone.  It comes back as failed, so the
    reader sees what happened instead of a progress bar that stops for ever.
    """
    for path in sorted(config.get_document_exports_dir().glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            job = ExportJob(**data)
        except (OSError, ValueError, TypeError) as e:
            logger.warning("Could not restore export job %s: %s", path.name, e)
            continue

        if job.status in (STATUS_PENDING, STATUS_RUNNING):
            job.status = STATUS_FAILED
            job.error = "The server stopped while this export was running."
            job.finished_at = job.finished_at or _now()
            _jobs[job.id] = job
            _persist(job)
        _jobs[job.id] = job


def list_jobs() -> list[ExportJob]:
    """Return the known jobs, newest first."""
    return sorted(_jobs.values(), key=lambda job: job.created_at, reverse=True)


def get_job(job_id: str) -> ExportJob | None:
    """Return one job, or None when it is unknown."""
    return _jobs.get(job_id)


def to_model(job: ExportJob) -> models.DocumentExportJob:
    """Build the API representation of a job."""
    return models.DocumentExportJob(
        id=job.id,
        doc_id=job.doc_id,
        title=job.title,
        status=job.status,
        progress=job.progress,
        completed_chunks=job.completed_chunks,
        total_chunks=job.total_chunks,
        created_at=job.created_at,
        finished_at=job.finished_at,
        error=job.error,
        audio_name=job.audio_name,
        audio_size=job.audio_size,
        duration_ms=job.duration_ms,
        profile_id=job.profile_id,
        engine=job.engine,
    )


def _resample(audio: np.ndarray, source_rate: int, target_rate: int) -> np.ndarray:
    """Change the sample rate of an audio array with linear interpolation.

    Engines normally answer with one fixed sample rate, so this only runs
    when an engine mixes rates or when its rate cannot be encoded as MPEG
    audio.  Linear interpolation is good enough for speech and needs no
    extra dependency.
    """
    if source_rate == target_rate or len(audio) == 0:
        return audio
    target_length = max(1, round(len(audio) * target_rate / source_rate))
    positions = np.linspace(0.0, len(audio) - 1, target_length)
    return np.interp(positions, np.arange(len(audio)), audio).astype(np.float32)


def start_export(
    *,
    session: models.DocumentSession,
    profile_id: str,
    engine: str,
    model_size: str | None = None,
    language: str | None = None,
    seed: int | None = None,
    instruct: str | None = None,
    pitch: float | None = None,
    normalize: bool = True,
    translate: bool = False,
    translation_model: str | None = None,
    translation_source: str | None = None,
    translation_target: str | None = None,
) -> ExportJob:
    """Start a background export and return the job that was created.

    Args:
        session: The document to speak.
        profile_id: The voice to speak it with.
        engine: The engine to speak it with.
        model_size: The model size to load, when the engine has several.
        language: The language rules to read with; None lets the reader
            work the language out per chunk.
        seed: The random seed, for a reproducible voice.
        instruct: An extra instruction for engines that support one.
        pitch: A pitch shift in semitones.
        normalize: Whether to normalize the loudness of the result.
        translate: Whether to translate the document first and speak the
            translation.
        translation_model: The model that translates it.
        translation_source: The language the document is written in.
        translation_target: The language to translate it into.

    Returns:
        The new job.  Its audio is not ready yet.
    """
    job = ExportJob(
        id=uuid.uuid4().hex[:12],
        doc_id=session.doc_id,
        title=session.title,
        status=STATUS_PENDING,
        total_chunks=len(session.chunks),
        created_at=_now(),
        profile_id=profile_id,
        engine=engine,
        request={
            "model_size": model_size,
            "language": language,
            "seed": seed,
            "instruct": instruct,
            "pitch": pitch,
            "normalize": normalize,
            "translate": translate,
            "translation_model": translation_model,
            "translation_source": translation_source,
            "translation_target": translation_target,
        },
    )
    _jobs[job.id] = job
    _persist(job)

    task = asyncio.create_task(_run_export(job, session))
    _tasks[job.id] = task
    task.add_done_callback(lambda finished: _tasks.pop(job.id, None))
    logger.info("Started export %s for %s (%d chunks)", job.id, session.title, job.total_chunks)
    return job


async def _build_voice_prompt(job: ExportJob) -> dict:
    """Build the voice prompt of the profile the job reads with.

    The job outlives the request that started it, so it needs a database
    session of its own.
    """
    from ..database import session as database_session

    db = database_session.SessionLocal()
    try:
        return await profiles.create_voice_prompt_for_profile(job.profile_id, db, engine=job.engine)
    finally:
        db.close()


async def _run_export(job: ExportJob, session: models.DocumentSession) -> None:
    """Speak a whole document and write it to an MP3 file."""
    import soundfile as sf

    job.status = STATUS_RUNNING
    job.total_chunks = len(session.chunks)
    _persist(job)

    audio_path = _audio_file(job.id)
    request = job.request
    handle = None
    target_rate: int | None = None
    samples_written = 0

    try:
        await narration.prepare_engine(job.engine, request.get("model_size"))
        voice_prompt = await _build_voice_prompt(job)

        if request.get("translate"):
            session = await documents.translate_session(
                session,
                model_name=request.get("translation_model"),
                source_language=request.get("translation_source"),
                target_language=request.get("translation_target"),
            )

        for chunk in session.chunks:
            language = narration.resolve_speech_language(request.get("language"), chunk, session, job.engine)
            audio, chunk_rate = await narration.synthesize_chunk(
                chunk,
                engine=job.engine,
                voice_prompt=voice_prompt,
                language=language,
                seed=request.get("seed"),
                instruct=request.get("instruct"),
                pitch=request.get("pitch"),
                normalize=bool(request.get("normalize", True)),
            )

            if handle is None:
                target_rate = chunk_rate if chunk_rate in MP3_SAMPLE_RATES else FALLBACK_SAMPLE_RATE
                handle = sf.SoundFile(
                    str(audio_path),
                    mode="w",
                    format="MP3",
                    samplerate=target_rate,
                    channels=1,
                )
            if chunk_rate != target_rate:
                audio = _resample(audio, chunk_rate, target_rate)

            handle.write(audio)
            samples_written += len(audio)
            job.completed_chunks += 1
            _persist(job)
    except asyncio.CancelledError:
        job.status = STATUS_CANCELLED
        job.error = "The export was cancelled."
        job.finished_at = _now()
        _persist(job)
        raise
    except Exception as e:
        logger.exception("Export %s failed", job.id)
        job.status = STATUS_FAILED
        job.error = str(e)
        job.finished_at = _now()
        _persist(job)
        return
    finally:
        if handle is not None:
            handle.close()

    job.status = STATUS_DONE
    job.finished_at = _now()
    job.audio_path = str(audio_path)
    job.audio_name = f"{job.title}.mp3"
    job.audio_size = audio_path.stat().st_size if audio_path.exists() else None
    job.duration_ms = int(samples_written / target_rate * 1000) if target_rate else None
    _persist(job)
    logger.info("Export %s finished: %s bytes", job.id, job.audio_size)


def cancel_job(job_id: str) -> bool:
    """Cancel a running job and report whether there was one to cancel."""
    job = _jobs.get(job_id)
    if job is None:
        return False
    if job.status in (STATUS_PENDING, STATUS_RUNNING):
        task = _tasks.get(job_id)
        if task is not None and not task.done():
            task.cancel()
        job.status = STATUS_CANCELLED
        job.error = "The export was cancelled."
        job.finished_at = _now()
        _persist(job)
    return True


def delete_job(job_id: str) -> bool:
    """Remove a job and its files, and report whether it existed."""
    job = _jobs.pop(job_id, None)
    if job is None:
        return False

    task = _tasks.pop(job_id, None)
    if task is not None and not task.done():
        task.cancel()

    for path in (_job_file(job_id), _audio_file(job_id)):
        try:
            path.unlink(missing_ok=True)
        except OSError as e:
            logger.warning("Could not delete %s: %s", path, e)
    return True
