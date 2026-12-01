"""Shared synthesis logic for the document reader and the MP3 exporter.

The reader speaks one chunk at a time and streams the audio to the browser.
The exporter speaks the whole document in the background and writes it to an
MP3 file.  Both need the same three things: the language a chunk should be
read with, an engine that is loaded and ready, and one chunk of audio.

Keeping that logic here means the two paths can never drift apart.  The
exporter also shares the reader's lock: one engine writes at a time, and
two engines writing at the same time corrupt each other's output.
"""

import asyncio
import contextvars
import logging
import weakref

import numpy as np

from .. import models

logger = logging.getLogger(__name__)

DEFAULT_MODEL_SIZE = "0.6B"


class LoopLocalLock:
    """An async lock that is created per event loop.

    The server runs one event loop, but the test client creates a new one
    for every request, and a plain :class:`asyncio.Lock` refuses to be used
    from a second loop.  Holding one lock per loop keeps the mutual
    exclusion inside a loop without breaking across loops.
    """

    def __init__(self) -> None:
        self._locks: weakref.WeakKeyDictionary = weakref.WeakKeyDictionary()
        self._held: contextvars.ContextVar = contextvars.ContextVar("listenar_narration_lock", default=None)

    def _lock_for_current_loop(self) -> asyncio.Lock:
        """Return the lock of the loop that is running right now."""
        loop = asyncio.get_running_loop()
        lock = self._locks.get(loop)
        if lock is None:
            lock = asyncio.Lock()
            self._locks[loop] = lock
        return lock

    async def __aenter__(self) -> "LoopLocalLock":
        lock = self._lock_for_current_loop()
        await lock.acquire()
        self._held.set(lock)
        return self

    async def __aexit__(self, exc_type, exc, traceback) -> None:
        lock = self._held.get()
        self._held.set(None)
        if lock is not None:
            lock.release()


# One engine at a time.  The reader prefetches the next chunk while the
# current one plays, and the exporter synthesizes in the background; two
# engines writing at the same time corrupt each other's output.
synthesis_lock = LoopLocalLock()


def resolve_speech_language(
    requested: str | None,
    chunk: models.DocumentChunk,
    session: models.DocumentSession,
    engine: str,
) -> str:
    """Decide which language rules a chunk should be read with.

    A translated document is read in its target language, whatever the client
    asked for: the words the engine gets are the translated ones.

    Otherwise an explicit choice from the client always wins.  Without one the
    reader works the language out per sentence, because a Chinese paragraph
    often carries English product names and code identifiers:

    - Engines that detect the language themselves get ``"auto"`` for a mixed
      chunk, so they read the Chinese and the English with their own rules.
    - Everything else falls back to the language detected for the chunk.
      G2P engines (Kokoro) additionally cut mixed chunks into single-language
      runs themselves, so the chunk language only matters for pure text.
    """
    from ..backends import engine_supports_auto_language
    from ..utils.language_runs import is_mixed_language

    if session.translation is not None:
        return session.translation.target_language

    choice = (requested or "").strip().lower()
    if choice not in ("", "auto", "mixed"):
        return choice

    if is_mixed_language(chunk.text) and engine_supports_auto_language(engine):
        return "auto"

    language = chunk.language
    if language == "mixed":
        language = session.language if session.language != "mixed" else "en"
    return language


async def prepare_engine(engine: str, model_size: str | None = None) -> str:
    """Make sure the engine is downloaded and loaded.

    Args:
        engine: The engine to prepare, e.g. ``"qwen"``.
        model_size: The requested model size; the engine's default is used
            when it is omitted or when the engine has no model sizes.

    Returns:
        The model size that was actually loaded.
    """
    from ..backends import engine_has_model_sizes, ensure_model_cached_or_raise, load_engine_model

    size = (model_size or DEFAULT_MODEL_SIZE) if engine_has_model_sizes(engine) else "default"
    await ensure_model_cached_or_raise(engine, size)
    await load_engine_model(engine, size)
    return size


async def synthesize_chunk(
    chunk: models.DocumentChunk,
    *,
    engine: str,
    voice_prompt: dict,
    language: str,
    seed: int | None = None,
    instruct: str | None = None,
    pitch: float | None = None,
    normalize: bool = True,
) -> tuple[np.ndarray, int]:
    """Speak one chunk of a document.

    The engine lock is held for the synthesis only.  Pitch shifting and
    normalization work on the audio in memory and never touch the engine,
    so the next chunk can start while the caller is still post-processing
    this one.

    Args:
        chunk: The chunk to speak.
        engine: The engine to speak it with.
        voice_prompt: The voice prompt of the profile that was chosen.
        language: The language rules to read the chunk with.
        seed: The random seed, for a reproducible voice.
        instruct: An extra instruction for engines that support one.
        pitch: A pitch shift in semitones.
        normalize: Whether to normalize the loudness of the result.

    Returns:
        The audio and the sample rate it was recorded at.
    """
    from ..backends import engine_needs_trim, engine_retries_runaway, get_tts_backend_for_engine
    from ..utils.chunked_tts import generate_chunked

    trim_fn = None
    runaway_detector = None
    if engine_needs_trim(engine):
        from ..utils.audio import trim_tts_output

        trim_fn = trim_tts_output
    if engine_retries_runaway(engine):
        from ..utils.audio import has_tts_runaway

        runaway_detector = has_tts_runaway

    tts_model = get_tts_backend_for_engine(engine)
    async with synthesis_lock:
        audio, sample_rate = await generate_chunked(
            tts_model,
            chunk.speech_text,
            voice_prompt,
            language=language,
            seed=seed,
            instruct=instruct,
            max_chunk_chars=max(len(chunk.speech_text), 1),
            crossfade_ms=0,
            trim_fn=trim_fn,
            runaway_detector=runaway_detector,
        )

    if pitch:
        from ..utils.effects import apply_effects

        audio = apply_effects(audio, sample_rate, [{"type": "pitch_shift", "params": {"semitones": pitch}}])

    if normalize:
        from ..utils.audio import normalize_audio

        audio = normalize_audio(audio)

    return np.asarray(audio, dtype=np.float32), sample_rate
