"""Document reading endpoints.

The reader works in three steps:

1. ``POST /documents/extract`` opens a file and returns its sentence queue,
   chunk queue and outline.
2. ``POST /documents/speak`` synthesizes one chunk at a time and returns the
   audio together with the sentence timings inside it, so the highlight
   always lands on a sentence boundary.
3. ``POST /documents/progress`` remembers where the reader stopped and which
   voice they were reading with, so the next visit resumes exactly there.

Synthesis for one document is serialized: the reader prefetches the next
chunk while the current one plays, and two engines writing at the same time
would corrupt each other's output.
"""

import asyncio
import json
import logging
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from .. import models
from ..database import Document as DBDocument, VoiceProfile as DBVoiceProfile, get_db
from ..services import documents, profiles, snippets, tts
from ..utils import system_memory

router = APIRouter()
logger = logging.getLogger(__name__)

DEFAULT_MODEL_SIZE = "0.6B"
TIMINGS_HEADER = "X-Voicebox-Timings"
CHUNK_HEADER = "X-Voicebox-Chunk-Index"
DURATION_HEADER = "X-Voicebox-Duration-Ms"
SAMPLE_RATE_HEADER = "X-Voicebox-Sample-Rate"
ENGINE_HEADER = "X-Voicebox-Engine"
MEMORY_HEADER = "X-Voicebox-Memory-Free"
MEMORY_VERDICT_HEADER = "X-Voicebox-Memory-Verdict"

_synthesis_lock = asyncio.Lock()


def _resolve_speech_language(
    requested: str | None,
    chunk: models.DocumentChunk,
    session: models.DocumentSession,
    engine: str,
) -> str:
    """Decide which language rules a chunk should be read with.

    An explicit choice from the client always wins.  Without one the reader
    works the language out per sentence, because a Chinese paragraph often
    carries English product names and code identifiers:

    - Engines that detect the language themselves get ``"auto"`` for a mixed
      chunk, so they read the Chinese and the English with their own rules.
    - Everything else falls back to the language detected for the chunk.
      G2P engines (Kokoro) additionally cut mixed chunks into single-language
      runs themselves, so the chunk language only matters for pure text.
    """
    from ..backends import engine_supports_auto_language
    from ..utils.language_runs import is_mixed_language

    choice = (requested or "").strip().lower()
    if choice not in ("", "auto", "mixed"):
        return choice

    if is_mixed_language(chunk.text) and engine_supports_auto_language(engine):
        return "auto"

    language = chunk.language
    if language == "mixed":
        language = session.language if session.language != "mixed" else "en"
    return language


def _load_session(db: Session, doc_id: str) -> models.DocumentSession | None:
    """Return the session for a document, reopening the file if needed.

    A session lives in memory while the document is being read, but the
    reader may come back to it after a restart -- the file is still on disk,
    so the document is simply parsed again.
    """
    session = documents.get_session(doc_id)
    if session is not None:
        return session

    record = db.query(DBDocument).filter_by(doc_id=doc_id).first()
    if record is None:
        return None
    try:
        return documents.extract_document(record.path)
    except (FileNotFoundError, ValueError) as exc:
        logger.warning("Could not reopen %s: %s", record.path, exc)
        return None


def _resolve_profile(db: Session, profile_id: str | None) -> DBVoiceProfile:
    """Find the voice to read with.

    Without an explicit profile the oldest cloned voice is used, because a
    cloned voice is the one the reader set up for themselves.
    """
    if profile_id:
        profile = db.query(DBVoiceProfile).filter_by(id=profile_id).first()
        if profile is None:
            raise HTTPException(status_code=404, detail="Profile not found")
        return profile

    profile = (
        db.query(DBVoiceProfile)
        .filter_by(voice_type="cloned")
        .order_by(DBVoiceProfile.created_at)
        .first()
    )
    if profile is None:
        profile = db.query(DBVoiceProfile).order_by(DBVoiceProfile.created_at).first()
    if profile is None:
        raise HTTPException(status_code=400, detail="Create a voice profile before reading a document.")
    return profile


def _upsert_document(db: Session, session: models.DocumentSession) -> DBDocument:
    """Create or refresh the history row of a document.

    The per-document voice settings are left alone: they belong to the
    reader, not to the file, and must survive re-opening the document.
    """
    record = db.query(DBDocument).filter_by(doc_id=session.doc_id).first()
    if record is None:
        record = DBDocument(
            doc_id=session.doc_id,
            path=session.path,
            title=session.title,
            language=session.language,
        )
        db.add(record)
    else:
        record.path = session.path
        record.title = session.title
        record.language = session.language
    record.last_opened_at = datetime.now(UTC)
    db.commit()
    db.refresh(record)
    return record


@router.post("/documents/extract", response_model=models.DocumentSession)
async def extract_document(
    data: models.DocumentExtractRequest,
    db: Session = Depends(get_db),
):
    """Open a document and prepare it for reading.

    Returns the sentence queue the highlight follows, the chunk queue the
    engine synthesizes, and the heading outline for navigation.
    """
    try:
        session = documents.extract_document(data.path)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    _upsert_document(db, session)
    return session


@router.post("/documents/speak")
async def speak_chunk(
    data: models.DocumentSpeakRequest,
    db: Session = Depends(get_db),
):
    """Synthesize one chunk of a document.

    The body is a WAV file.  The sentence timings inside the chunk travel in
    the ``X-Voicebox-Timings`` header so the reader can highlight while the
    audio plays instead of waiting for the whole document.
    """
    session = _load_session(db, data.doc_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Document is not open. Call /documents/extract first.")
    if data.chunk_index < 0 or data.chunk_index >= len(session.chunks):
        raise HTTPException(status_code=400, detail="Chunk index out of range.")
    chunk = session.chunks[data.chunk_index]

    profile = _resolve_profile(db, data.profile_id)
    engine = data.engine or profiles.default_engine_for_profile(profile)
    try:
        profiles.validate_profile_engine(profile, engine)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    from ..backends import (
        engine_has_model_sizes,
        engine_needs_trim,
        engine_retries_runaway,
        ensure_model_cached_or_raise,
        get_tts_backend_for_engine,
        load_engine_model,
    )

    model_size = (data.model_size or DEFAULT_MODEL_SIZE) if engine_has_model_sizes(engine) else "default"

    try:
        await ensure_model_cached_or_raise(engine, model_size)
        await load_engine_model(engine, model_size)
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Could not load the %s model", engine)
        raise HTTPException(status_code=500, detail=f"Could not load the {engine} model: {e}") from e

    voice_prompt = await profiles.create_voice_prompt_for_profile(profile.id, db, engine=engine)

    from ..utils.chunked_tts import generate_chunked

    trim_fn = None
    runaway_detector = None
    if engine_needs_trim(engine):
        from ..utils.audio import trim_tts_output

        trim_fn = trim_tts_output
    if engine_retries_runaway(engine):
        from ..utils.audio import has_tts_runaway

        runaway_detector = has_tts_runaway

    # Language handling.  An explicit choice from the client wins.  Otherwise
    # the reader works the language out per sentence: engines that detect the
    # language themselves get "auto" for a mixed chunk, while G2P engines
    # (Kokoro) split the chunk into single-language runs on their own.
    language = _resolve_speech_language(data.language, chunk, session, engine)

    tts_model = get_tts_backend_for_engine(engine)
    async with _synthesis_lock:
        try:
            audio, sample_rate = await generate_chunked(
                tts_model,
                chunk.text,
                voice_prompt,
                language=language,
                seed=data.seed,
                instruct=data.instruct,
                max_chunk_chars=max(len(chunk.text), 1),
                crossfade_ms=0,
                trim_fn=trim_fn,
                runaway_detector=runaway_detector,
            )
        except Exception as e:
            logger.exception("Synthesis failed for chunk %d", chunk.index)
            raise HTTPException(status_code=500, detail=f"Synthesis failed: {e}") from e

    if data.pitch:
        from ..utils.effects import apply_effects

        audio = apply_effects(audio, sample_rate, [{"type": "pitch_shift", "params": {"semitones": data.pitch}}])

    if data.normalize:
        from ..utils.audio import normalize_audio

        audio = normalize_audio(audio)

    duration_ms = int(len(audio) / sample_rate * 1000)
    chunk_sentences = session.sentences[chunk.first_sentence : chunk.last_sentence + 1]
    timings = documents.distribute_timings(chunk, chunk_sentences, duration_ms)
    wav_bytes = tts.audio_to_wav_bytes(audio, sample_rate)

    pressure = system_memory.memory_pressure()
    headers = {
        CHUNK_HEADER: str(chunk.index),
        DURATION_HEADER: str(duration_ms),
        SAMPLE_RATE_HEADER: str(sample_rate),
        TIMINGS_HEADER: json.dumps([timing.model_dump() for timing in timings]),
        ENGINE_HEADER: engine,
        MEMORY_HEADER: str(pressure.get("free_percent") or ""),
    }
    if pressure.get("verdict") in ("warning", "critical"):
        headers[MEMORY_VERDICT_HEADER] = str(pressure["verdict"])
    return Response(content=wav_bytes, media_type="audio/wav", headers=headers)


@router.get("/documents/memory")
async def read_memory_pressure():
    """Report how much memory the machine has left.

    The reader shows this as a warning when the machine is short on memory:
    synthesis slows down, and the reader should know why.
    """
    return system_memory.memory_pressure()


@router.get("/documents/history", response_model=models.DocumentHistoryResponse)
async def list_documents(db: Session = Depends(get_db)):
    """List the documents that have been read, most recent first."""
    records = db.query(DBDocument).order_by(DBDocument.last_opened_at.desc()).all()
    return models.DocumentHistoryResponse(
        documents=[models.DocumentRecordResponse.model_validate(record) for record in records]
    )


@router.post("/documents/progress", response_model=models.DocumentRecordResponse)
async def save_progress(
    data: models.DocumentProgressRequest,
    db: Session = Depends(get_db),
):
    """Remember the reading position and the voice settings of one document."""
    record = db.query(DBDocument).filter_by(doc_id=data.doc_id).first()
    if record is None:
        raise HTTPException(status_code=404, detail="Document not found")

    record.sentence_index = max(0, data.sentence_index)
    record.offset_ms = max(0, data.offset_ms)
    if data.total_duration_ms is not None:
        record.total_duration_ms = max(0, data.total_duration_ms)
    if data.profile_id is not None:
        record.profile_id = data.profile_id
    if data.rate is not None:
        record.rate = data.rate
    if data.pitch is not None:
        record.pitch = data.pitch
    if data.volume is not None:
        record.volume = data.volume
    if data.customized is not None:
        record.customized = data.customized
    record.last_opened_at = datetime.now(UTC)
    db.commit()
    db.refresh(record)
    return models.DocumentRecordResponse.model_validate(record)


@router.delete("/documents/history/{doc_id}")
async def forget_document(doc_id: str, db: Session = Depends(get_db)):
    """Remove a document from the reading history.

    The file itself is never touched -- only the memory of having read it.
    """
    record = db.query(DBDocument).filter_by(doc_id=doc_id).first()
    if record is None:
        raise HTTPException(status_code=404, detail="Document not found")
    db.delete(record)
    db.commit()
    return {"deleted": True, "doc_id": doc_id}


@router.post("/documents/snippets", response_model=models.SnippetResponse)
async def capture_snippet(
    data: models.SnippetCreateRequest,
    db: Session = Depends(get_db),
):
    """Save an excerpt of a document as a Markdown file.

    The file is the source of truth; the database only indexes it.
    """
    session = _load_session(db, data.doc_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Document is not open. Call /documents/extract first.")

    start = min(data.start_sentence, len(session.sentences) - 1)
    end = min(data.end_sentence, len(session.sentences) - 1)
    if start < 0 or end < start:
        raise HTTPException(status_code=400, detail="Invalid sentence range.")

    excerpt = "".join(sentence.display_text for sentence in session.sentences[start : end + 1]).strip()
    if not excerpt:
        raise HTTPException(status_code=400, detail="The selected range is empty.")

    snippet = snippets.create_snippet(
        db,
        doc_id=session.doc_id,
        source_path=session.path,
        source_title=session.title,
        text=excerpt,
        start_ms=data.start_ms,
        end_ms=data.end_ms,
        start_sentence=start,
        end_sentence=end,
        voice_profile=data.voice_profile,
        rate=data.rate,
    )
    return models.SnippetResponse.model_validate(snippet)


@router.get("/documents/snippets", response_model=models.SnippetListResponse)
async def list_snippets(
    doc_id: str | None = Query(None),
    db: Session = Depends(get_db),
):
    """List the captured excerpts, newest first."""
    rows = snippets.list_snippets(db, doc_id=doc_id)
    return models.SnippetListResponse(
        snippets=[models.SnippetResponse.model_validate(row) for row in rows]
    )


@router.get("/documents/snippets/tree")
async def snippet_tree(db: Session = Depends(get_db)):
    """List the captured excerpts grouped by the document they came from."""
    rows = snippets.list_snippets(db)
    grouped: dict[str, list[models.SnippetResponse]] = {}
    doc_ids: dict[str, str | None] = {}
    for row in rows:
        grouped.setdefault(row.source_title, []).append(models.SnippetResponse.model_validate(row))
        doc_ids.setdefault(row.source_title, row.doc_id)

    tree = [
        models.SnippetTreeNode(source_title=title, doc_id=doc_ids.get(title), snippets=items)
        for title, items in grouped.items()
    ]
    return tree


@router.get("/documents/snippets/{snippet_id}")
async def read_snippet(snippet_id: str, db: Session = Depends(get_db)):
    """Read the Markdown file of one captured excerpt."""
    snippet = snippets.get_snippet(db, snippet_id)
    if snippet is None:
        raise HTTPException(status_code=404, detail="Snippet not found")
    content = snippets.read_snippet(snippet)
    if not content:
        raise HTTPException(status_code=404, detail="The snippet file is missing.")
    return Response(content=content, media_type="text/markdown; charset=utf-8")


@router.delete("/documents/snippets/{snippet_id}")
async def delete_snippet(snippet_id: str, db: Session = Depends(get_db)):
    """Delete a captured excerpt, both its file and its index row."""
    if not snippets.delete_snippet(db, snippet_id):
        raise HTTPException(status_code=404, detail="Snippet not found")
    return {"deleted": True, "snippet_id": snippet_id}
