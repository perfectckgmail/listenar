"""Transcription endpoints."""

import asyncio
from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from .. import models
from ..services import transcribe
from ..services.task_queue import create_background_task
from ..utils.tasks import get_task_manager
from ..utils.uploads import save_upload_to_temp

router = APIRouter()

UPLOAD_CHUNK_SIZE = 1024 * 1024  # 1MB
# The same ceiling /generate/import puts on an imported clip.
TRANSCRIBE_MAX_BYTES = 200 * 1024 * 1024  # 200 MB

# Whisper always works on 16 kHz mono audio.
WHISPER_SAMPLE_RATE = 16000

# Same set profiles.py accepts for voice samples. librosa picks its decoder from the
# file extension, so the temp file has to keep the uploaded one.
ALLOWED_AUDIO_EXTS = {".wav", ".mp3", ".m4a", ".ogg", ".flac", ".aac", ".webm", ".opus"}


@router.post("/transcribe", response_model=models.TranscriptionResponse)
async def transcribe_audio(
    file: UploadFile = File(...),
    language: str | None = Form(None),
    model: str | None = Form(None),
):
    """Transcribe audio file to text."""
    uploaded_ext = Path(file.filename or "").suffix.lower()
    file_suffix = uploaded_ext if uploaded_ext in ALLOWED_AUDIO_EXTS else ".wav"

    tmp_path = str(
        await save_upload_to_temp(file, max_bytes=TRANSCRIBE_MAX_BYTES, suffix=file_suffix)
    )

    stt_path = tmp_path
    temp_paths = [tmp_path]
    try:
        from ..utils.audio import load_audio, save_audio, trim_speech_edges
        from ..backends import WHISPER_HF_REPOS, load_stt_model

        audio, sr = await asyncio.to_thread(load_audio, tmp_path, sample_rate=WHISPER_SAMPLE_RATE)
        duration = len(audio) / sr

        # The STT backend (mlx_audio.stt -> miniaudio) only decodes
        # WAV/FLAC/MP3/Vorbis, so browser recordings uploaded as WebM/Opus
        # fail with "unsupported file format" (issue: web-mode dictation).
        # librosa already decoded the file above (it falls back to
        # audioread/ffmpeg for exotic containers), so re-encode that PCM to a
        # temp WAV and hand *that* to Whisper. WAV inputs pass through
        # unchanged.
        if file_suffix != ".wav":
            stt_path = f"{tmp_path}.stt.wav"
            temp_paths.append(stt_path)
            await asyncio.to_thread(save_audio, audio, stt_path, sr)

        # Whisper keeps decoding after the speaker stops and hallucinates in
        # the leftover silence — on Chinese that shows up as a repeated phrase
        # or a language switch, which is what users see as garbled text.
        # Cutting the silence removes the room the hallucination happens in.
        trimmed, speech_end = await asyncio.to_thread(trim_speech_edges, audio, sr)
        if len(trimmed) != len(audio):
            stt_path = f"{tmp_path}.trimmed.wav"
            temp_paths.append(stt_path)
            await asyncio.to_thread(save_audio, trimmed, stt_path, sr)

        whisper_model = transcribe.get_whisper_model()
        model_size = model if model else whisper_model.model_size

        valid_sizes = list(WHISPER_HF_REPOS.keys())
        if model_size not in valid_sizes:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid model size '{model_size}'. Must be one of: {', '.join(valid_sizes)}",
            )

        already_loaded = whisper_model.is_loaded() and whisper_model.model_size == model_size
        if not already_loaded and not whisper_model._is_model_cached(model_size):
            progress_model_name = f"whisper-{model_size}"
            task_manager = get_task_manager()

            async def download_whisper_background():
                try:
                    await load_stt_model(whisper_model, model_size)
                    task_manager.complete_download(progress_model_name)
                except Exception as e:
                    task_manager.error_download(progress_model_name, str(e))

            task_manager.start_download(progress_model_name)
            create_background_task(download_whisper_background())

            raise HTTPException(
                status_code=202,
                detail={
                    "message": f"Whisper model {model_size} is being downloaded. Please wait and try again.",
                    "model_name": progress_model_name,
                    "downloading": True,
                },
            )

        await load_stt_model(whisper_model, model_size)
        text = await whisper_model.transcribe(stt_path, language, model_size, speech_end)

        return models.TranscriptionResponse(
            text=text,
            duration=duration,
        )

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        for temp_path in temp_paths:
            Path(temp_path).unlink(missing_ok=True)
