"""
Pydantic models for request/response validation.
"""

from pydantic import BaseModel, Field, model_validator
from typing import Any, Optional, List
from datetime import datetime

from .utils.capture_chords import (
    default_capture_snippet_chord,
    default_push_to_talk_chord,
    default_toggle_to_talk_chord,
)


class VoiceProfileCreate(BaseModel):
    """Request model for creating a voice profile."""

    name: str = Field(..., min_length=1, max_length=100)
    description: Optional[str] = Field(None, max_length=500)
    language: str = Field(
        default="en", pattern="^(auto|zh|en|ja|ko|de|fr|ru|pt|es|it|he|ar|da|el|fi|hi|ms|nl|no|pl|sv|sw|tr)$"
    )
    voice_type: Optional[str] = Field(default="cloned", pattern="^(cloned|preset|designed)$")
    preset_engine: Optional[str] = Field(None, max_length=50)
    preset_voice_id: Optional[str] = Field(None, max_length=100)
    design_prompt: Optional[str] = Field(None, max_length=2000)
    default_engine: Optional[str] = Field(None, max_length=50)
    personality: Optional[str] = Field(None, max_length=2000)


class VoiceProfileResponse(BaseModel):
    """Response model for voice profile."""

    id: str
    name: str
    description: Optional[str]
    language: str
    avatar_path: Optional[str] = None
    effects_chain: Optional[List["EffectConfig"]] = None
    voice_type: str = "cloned"
    preset_engine: Optional[str] = None
    preset_voice_id: Optional[str] = None
    design_prompt: Optional[str] = None
    default_engine: Optional[str] = None
    personality: Optional[str] = None
    # The languages this voice can read.  The reader offers only the voices
    # that can speak the language it is about to read.
    speaks_languages: list[str] = []
    generation_count: int = 0
    sample_count: int = 0
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class ProfileSampleCreate(BaseModel):
    """Request model for adding a sample to a profile."""

    reference_text: str = Field(..., min_length=1, max_length=1000)


class ProfileSampleUpdate(BaseModel):
    """Request model for updating a profile sample."""

    reference_text: str = Field(..., min_length=1, max_length=1000)


class ProfileSampleResponse(BaseModel):
    """Response model for profile sample."""

    id: str
    profile_id: str
    audio_path: str
    reference_text: str

    class Config:
        from_attributes = True


class GenerationRequest(BaseModel):
    """Request model for voice generation."""

    profile_id: str
    text: str = Field(..., min_length=1, max_length=50000)
    language: str = Field(
        default="en", pattern="^(auto|zh|en|ja|ko|de|fr|ru|pt|es|it|he|ar|da|el|fi|hi|ms|nl|no|pl|sv|sw|tr)$"
    )
    seed: Optional[int] = Field(None, ge=0)
    model_size: Optional[str] = Field(default="1.7B", pattern="^(1\\.7B|0\\.6B|1B|3B)$")
    instruct: Optional[str] = Field(None, max_length=500)
    engine: Optional[str] = Field(
        default=None,
        pattern="^(qwen|qwen_custom_voice|qwen_voice_design|luxtts|chatterbox|chatterbox_turbo|tada|kokoro|omnivoice)$",
    )
    personality: bool = Field(
        default=False,
        description="When true and the profile has a personality prompt, the input text is rewritten in-character before TTS.",
    )
    max_chunk_chars: int = Field(
        default=800, ge=100, le=5000, description="Max characters per chunk for long text splitting"
    )
    crossfade_ms: int = Field(
        default=50, ge=0, le=500, description="Crossfade duration in ms between chunks (0 for hard cut)"
    )
    normalize: bool = Field(default=True, description="Normalize output audio volume")
    effects_chain: Optional[List["EffectConfig"]] = Field(
        None, description="Effects chain to apply after generation (overrides profile default)"
    )
    translated_from: Optional[str] = Field(
        None,
        max_length=16,
        description="The language the text was written in when it was translated. Set only when the text was translated before it was read out loud.",
    )
    original_text: str | None = Field(
        None,
        description="The wording before the translation, so the history can show the original next to the translation.",
    )


class GenerationResponse(BaseModel):
    """Response model for voice generation."""

    id: str
    profile_id: str
    text: str
    language: str
    audio_path: Optional[str] = None
    duration: Optional[float] = None
    seed: Optional[int] = None
    instruct: Optional[str] = None
    engine: Optional[str] = "qwen"
    model_size: Optional[str] = None
    status: str = "completed"
    error: Optional[str] = None
    is_favorited: bool = False
    source: str = "manual"
    translated_from: Optional[str] = None
    original_text: str | None = None
    created_at: datetime
    versions: Optional[List["GenerationVersionResponse"]] = None
    active_version_id: Optional[str] = None

    class Config:
        from_attributes = True


class HistoryQuery(BaseModel):
    """Query model for generation history."""

    profile_id: Optional[str] = None
    search: Optional[str] = None
    limit: int = Field(default=50, ge=1, le=100)
    offset: int = Field(default=0, ge=0)


class HistoryBatchDeleteRequest(BaseModel):
    """The generations the reader ticked and wants gone."""

    ids: list[str] = Field(
        default_factory=list,
        description="The ids of the generations to delete. Ids that are unknown are skipped.",
    )


class HistoryResponse(BaseModel):
    """Response model for history entry (includes profile name)."""

    id: str
    profile_id: str
    profile_name: str
    text: str
    language: str
    audio_path: Optional[str] = None
    duration: Optional[float] = None
    seed: Optional[int] = None
    instruct: Optional[str] = None
    engine: Optional[str] = "qwen"
    model_size: Optional[str] = None
    status: str = "completed"
    error: Optional[str] = None
    is_favorited: bool = False
    source: str = "manual"
    translated_from: Optional[str] = None
    original_text: str | None = None
    created_at: datetime
    versions: Optional[List["GenerationVersionResponse"]] = None
    active_version_id: Optional[str] = None

    class Config:
        from_attributes = True


class HistoryListResponse(BaseModel):
    """Response model for history list."""

    items: List[HistoryResponse]
    total: int


class TranscriptionRequest(BaseModel):
    """Request model for audio transcription."""

    language: Optional[str] = Field(None, pattern="^(en|zh|ja|ko|de|fr|ru|pt|es|it)$")
    model: Optional[str] = Field(None, pattern="^(base|small|medium|large|turbo)$")


class TranscriptionResponse(BaseModel):
    """Response model for transcription."""

    text: str
    duration: float


class RefinementFlagsModel(BaseModel):
    """Boolean toggles that drive the refinement prompt builder."""

    smart_cleanup: bool = True
    self_correction: bool = True
    preserve_technical: bool = True


class CaptureResponse(BaseModel):
    """Response model for a capture."""

    id: str
    audio_path: str
    source: str
    language: Optional[str] = None
    duration_ms: Optional[int] = None
    transcript_raw: str
    transcript_refined: Optional[str] = None
    transcript_translated: str | None = None
    stt_model: Optional[str] = None
    llm_model: Optional[str] = None
    translation_model: str | None = None
    translation_source: str | None = None
    translation_target: str | None = None
    refinement_flags: Optional[RefinementFlagsModel] = None
    created_at: datetime

    class Config:
        from_attributes = True


class CaptureListResponse(BaseModel):
    """Response model for paginated capture list."""

    items: List[CaptureResponse]
    total: int


class CaptureCreateResponse(CaptureResponse):
    """
    Response model for ``POST /captures``.

    Adds ``auto_refine`` and ``allow_auto_paste`` — the server-side settings
    captured at the moment the capture was created. The client reads these to
    decide whether to chain a refinement request and whether to fire the
    synthetic-paste pipeline, so it doesn't need a synced local copy of the
    capture_settings table across sibling Tauri webviews.
    """

    auto_refine: bool
    allow_auto_paste: bool


class CaptureRefineRequest(BaseModel):
    """Request to refine a capture's transcript via the LLM."""

    flags: Optional[RefinementFlagsModel] = None
    model_size: Optional[str] = Field(default=None, pattern="^(0\\.6B|1\\.7B|4B)$")


class CaptureRetranscribeRequest(BaseModel):
    """Request to re-run STT on a capture's audio with a different model."""

    model: Optional[str] = Field(None, pattern="^(base|small|medium|large|turbo)$")
    language: Optional[str] = Field(None, pattern="^(en|zh|ja|ko|de|fr|ru|pt|es|it)$")


class CaptureTranslateRequest(BaseModel):
    """Request to translate a capture's transcript.

    The capture keeps both languages: the transcript it was recorded with,
    and the translation the reader asked for.
    """

    model_name: str = Field(..., min_length=1, max_length=100)
    source_language: str | None = Field(default=None, max_length=10)
    target_language: str = Field(..., min_length=1, max_length=10)


class CaptureSettingsResponse(BaseModel):
    """Server-persisted defaults for the capture / refine flow."""

    stt_model: str = Field(default="turbo", pattern="^(base|small|medium|large|turbo)$")
    language: str = Field(default="auto")
    auto_refine: bool = True
    llm_model: str = Field(default="0.6B", pattern="^(0\\.6B|1\\.7B|4B)$")
    smart_cleanup: bool = True
    self_correction: bool = True
    preserve_technical: bool = True
    allow_auto_paste: bool = True
    default_playback_voice_id: Optional[str] = None
    hotkey_enabled: bool = False
    chord_push_to_talk_keys: List[str] = Field(default_factory=default_push_to_talk_chord)
    chord_toggle_to_talk_keys: List[str] = Field(default_factory=default_toggle_to_talk_chord)
    chord_capture_snippet_keys: list[str] = Field(default_factory=default_capture_snippet_chord)
    # Whether the reader's capture chord is armed. Independent from
    # ``hotkey_enabled`` so a reader-only install can capture passages
    # without downloading the dictation models.
    snippet_capture_enabled: bool = True
    # How many seconds back the capture chord reaches when it keeps the
    # passage that was just read.
    snippet_rewind_seconds: int = Field(default=15, ge=5, le=300)
    custom_llm_endpoint: Optional[str] = None
    custom_llm_model: Optional[str] = None
    # Provider credential — write-only. The response reports whether one is
    # configured but never echoes the value, so the settings API can't be
    # used to exfiltrate stored keys and the frontend can't rehydrate them
    # into React state where a browser cache could pick them up.
    custom_llm_api_key_configured: bool = False

    @model_validator(mode="before")
    @classmethod
    def _mask_custom_llm_api_key(cls, data: Any) -> Any:
        """Replace the raw ``custom_llm_api_key`` with a boolean ``_configured`` flag.

        Runs before field validation so the stored credential is never
        materialised on a Response instance, even in memory. Accepts both
        SQLAlchemy ORM rows (``from_attributes=True`` path) and plain dicts
        so tests that construct the model directly get the same treatment.
        """
        if isinstance(data, dict):
            raw_key = data.pop("custom_llm_api_key", None)
            data.setdefault("custom_llm_api_key_configured", bool(raw_key))
            return data
        # ORM row — build a snapshot dict, drop the secret, and hand the
        # rest to Pydantic. ``from_attributes`` won't reach the raw
        # attribute anymore because the returned dict wins.
        columns = getattr(getattr(data, "__table__", None), "columns", None)
        if columns is None:
            return data
        snapshot = {c.name: getattr(data, c.name, None) for c in columns}
        raw_key = snapshot.pop("custom_llm_api_key", None)
        snapshot["custom_llm_api_key_configured"] = bool(raw_key)
        return snapshot

    class Config:
        from_attributes = True


class CaptureSettingsUpdate(BaseModel):
    """Partial update for capture settings — every field is optional."""

    stt_model: Optional[str] = Field(default=None, pattern="^(base|small|medium|large|turbo)$")
    language: Optional[str] = None
    auto_refine: Optional[bool] = None
    llm_model: Optional[str] = Field(default=None, pattern="^(0\\.6B|1\\.7B|4B)$")
    smart_cleanup: Optional[bool] = None
    self_correction: Optional[bool] = None
    preserve_technical: Optional[bool] = None
    allow_auto_paste: Optional[bool] = None
    default_playback_voice_id: Optional[str] = None
    hotkey_enabled: Optional[bool] = None
    chord_push_to_talk_keys: Optional[List[str]] = Field(default=None, min_length=1, max_length=6)
    chord_toggle_to_talk_keys: Optional[List[str]] = Field(default=None, min_length=1, max_length=6)
    chord_capture_snippet_keys: list[str] | None = Field(default=None, min_length=1, max_length=6)
    snippet_capture_enabled: bool | None = None
    snippet_rewind_seconds: int | None = Field(default=None, ge=5, le=300)
    custom_llm_endpoint: Optional[str] = None
    custom_llm_model: Optional[str] = None
    custom_llm_api_key: Optional[str] = None


class GenerationSettingsResponse(BaseModel):
    """Server-persisted defaults for the generation flow."""

    max_chunk_chars: int = Field(default=800, ge=100, le=5000)
    crossfade_ms: int = Field(default=50, ge=0, le=500)
    normalize_audio: bool = True
    autoplay_on_generate: bool = False

    class Config:
        from_attributes = True


class GenerationSettingsUpdate(BaseModel):
    """Partial update for generation settings — every field is optional."""

    max_chunk_chars: Optional[int] = Field(default=None, ge=100, le=5000)
    crossfade_ms: Optional[int] = Field(default=None, ge=0, le=500)
    normalize_audio: Optional[bool] = None
    autoplay_on_generate: Optional[bool] = None


class MCPClientBindingResponse(BaseModel):
    """Per-MCP-client voice binding — what voice / engine the server should
    use when a given client_id calls listenar_speak without args, plus an
    opt-in personality-rewrite default."""

    client_id: str
    label: Optional[str] = None
    profile_id: Optional[str] = None
    default_engine: Optional[str] = Field(
        None,
        pattern="^(qwen|qwen_custom_voice|qwen_voice_design|luxtts|chatterbox|chatterbox_turbo|tada|kokoro|omnivoice)$",
    )
    default_personality: bool = False
    last_seen_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class MCPClientBindingUpsert(BaseModel):
    """Create or update a binding. Matched by ``client_id``."""

    client_id: str = Field(..., min_length=1, max_length=64)
    label: Optional[str] = Field(None, max_length=128)
    profile_id: Optional[str] = None
    default_engine: Optional[str] = Field(
        None,
        pattern="^(qwen|qwen_custom_voice|qwen_voice_design|luxtts|chatterbox|chatterbox_turbo|tada|kokoro|omnivoice)$",
    )
    default_personality: bool = False


class MCPClientBindingListResponse(BaseModel):
    items: List[MCPClientBindingResponse]


class SpeakRequest(BaseModel):
    """Body for POST /speak — non-MCP REST surface that mirrors listenar_speak."""

    text: str = Field(..., min_length=1, max_length=10000)
    profile: Optional[str] = Field(
        None,
        description="Voice profile name or id. Falls back to per-client binding, then default.",
    )
    engine: Optional[str] = Field(
        None,
        pattern="^(qwen|qwen_custom_voice|qwen_voice_design|luxtts|chatterbox|chatterbox_turbo|tada|kokoro|omnivoice)$",
    )
    personality: Optional[bool] = Field(
        None,
        description="When true and the profile has a personality prompt, the input text is rewritten in-character before TTS. When null, the per-client binding's default_personality flag decides.",
    )
    language: Optional[str] = Field(
        None,
        pattern="^(auto|zh|en|ja|ko|de|fr|ru|pt|es|it|he|ar|da|el|fi|hi|ms|nl|no|pl|sv|sw|tr)$",
    )


class LLMGenerateRequest(BaseModel):
    """Request model for LLM text generation."""

    prompt: str = Field(..., min_length=1, max_length=50000)
    system: Optional[str] = Field(None, max_length=4000)
    model_size: Optional[str] = Field(default="0.6B", pattern="^(0\\.6B|1\\.7B|4B)$")
    max_tokens: int = Field(default=512, ge=1, le=4096)
    temperature: float = Field(default=0.7, ge=0.0, le=2.0)
    # Few-shot (user, assistant) pairs prepended as real chat turns.
    # Used by the refinement service to pin tricky rules (imperatives
    # staying imperatives, technical-term punctuation) that small models
    # lose when the examples live inline in the system prompt.
    examples: Optional[List[List[str]]] = Field(default=None, max_length=8)


class LLMGenerateResponse(BaseModel):
    """Response model for LLM text generation."""

    text: str
    model_size: str


# ── Profile personality endpoint ──────────────────────────────────────
# The sole standalone personality endpoint is ``/profiles/{id}/compose``,
# which produces a fresh in-character utterance the UI drops into the
# generate textarea. Rewrite is now reached via ``/generate`` with
# ``personality=true``.


class PersonalityTextResponse(BaseModel):
    """Response returned by the ``/profiles/{id}/compose`` endpoint."""

    text: str
    model_size: str


class ModelReadiness(BaseModel):
    """Per-model entry in the dictation readiness checklist.

    ``model_name`` is the canonical id used by ``POST /models/download`` so the
    frontend can wire a one-click "Download" button without a second lookup.
    ``size`` is the user's chosen variant (e.g. "turbo", "0.6B"); ``display_name``
    is what the checklist row should show ("Whisper Turbo").
    """

    ready: bool
    model_name: str
    display_name: str
    size: str
    size_mb: Optional[int] = None


class CaptureReadinessResponse(BaseModel):
    """Backend gates that must be green before the global hotkey will fire.

    The frontend combines this with its own TCC permission checks (input
    monitoring, accessibility) into the full dictation readiness checklist.
    Hotkey-enabled is the user's intent toggle and lives outside this struct.
    """

    stt: ModelReadiness
    llm: ModelReadiness


class HealthResponse(BaseModel):
    """Response model for health check."""

    status: str
    model_loaded: bool
    model_downloaded: Optional[bool] = None  # Whether model is cached/downloaded
    model_size: Optional[str] = None  # Current model size if loaded
    gpu_available: bool
    gpu_type: Optional[str] = None  # GPU type (CUDA, MPS, or None)
    vram_used_mb: Optional[float] = None
    backend_type: Optional[str] = None  # Backend type (mlx or pytorch)
    backend_variant: Optional[str] = None  # Binary variant (cpu, cuda, or rocm)
    supports_rocm: bool = False  # AMD GPU on Windows or Linux (/dev/kfd) — ROCm backend applicable
    gpu_compatibility_warning: Optional[str] = None  # Warning if GPU arch unsupported
    cloud_enabled: bool = False  # LISTENAR_CLOUD_ENABLED — the app shows the Cloud section only when true


class DirectoryCheck(BaseModel):
    """Health status for a single directory."""

    path: str
    exists: bool
    writable: bool
    error: Optional[str] = None


class FilesystemHealthResponse(BaseModel):
    """Response model for filesystem health check."""

    healthy: bool
    disk_free_mb: Optional[float] = None
    disk_total_mb: Optional[float] = None
    directories: List[DirectoryCheck]


class ModelStatus(BaseModel):
    """Response model for model status."""

    model_name: str
    display_name: str
    hf_repo_id: Optional[str] = None  # HuggingFace repository ID
    downloaded: bool
    downloading: bool = False  # True if download is in progress
    size_mb: Optional[float] = None
    loaded: bool = False


class ModelStatusListResponse(BaseModel):
    """Response model for model status list."""

    models: List[ModelStatus]


class ModelDownloadRequest(BaseModel):
    """Request model for triggering model download."""

    model_name: str


class ModelLoadRequest(BaseModel):
    """Request model for loading or unloading a model by name.

    ``model_name`` is one of the ids returned by ``GET /models/status``
    (e.g. ``"kokoro"``, ``"qwen-tts-0.6B"``, ``"whisper-turbo"``).
    ``model_size`` is the legacy Qwen-only selector, kept so existing
    ``POST /models/load?model_size=0.6B`` callers keep working.
    """

    model_name: Optional[str] = None
    model_size: Optional[str] = None


class ModelMigrateRequest(BaseModel):
    """Request model for migrating models to a new directory."""

    destination: str


class CacheItem(BaseModel):
    """One pile of files that can be reclaimed."""

    category: str
    name: str
    path: str
    size_mb: float


class CacheUsageResponse(BaseModel):
    """Response model for the cache usage report."""

    items: list[CacheItem]
    total_mb: float


class CacheCleanupResponse(BaseModel):
    """Response model for a cache cleanup run."""

    items: list[CacheItem]
    freed_mb: float
    removed: int


class ActiveDownloadTask(BaseModel):
    """Response model for active download task."""

    model_name: str
    status: str
    started_at: datetime
    error: Optional[str] = None
    error_code: Optional[str] = None
    progress: Optional[float] = None  # 0-100 percentage
    current: Optional[int] = None  # bytes downloaded
    total: Optional[int] = None  # total bytes
    filename: Optional[str] = None  # current file being downloaded


class ActiveGenerationTask(BaseModel):
    """Response model for active generation task."""

    task_id: str
    profile_id: str
    text_preview: str
    started_at: datetime


class ActiveTasksResponse(BaseModel):
    """Response model for active tasks."""

    downloads: List[ActiveDownloadTask]
    generations: List[ActiveGenerationTask]


class AudioChannelCreate(BaseModel):
    """Request model for creating an audio channel."""

    name: str = Field(..., min_length=1, max_length=100)
    device_ids: List[str] = Field(default_factory=list)


class AudioChannelUpdate(BaseModel):
    """Request model for updating an audio channel."""

    name: Optional[str] = Field(None, min_length=1, max_length=100)
    device_ids: Optional[List[str]] = None


class AudioChannelResponse(BaseModel):
    """Response model for audio channel."""

    id: str
    name: str
    is_default: bool
    device_ids: List[str]
    created_at: datetime

    class Config:
        from_attributes = True


class ChannelVoiceAssignment(BaseModel):
    """Request model for assigning voices to a channel."""

    profile_ids: List[str]


class ProfileChannelAssignment(BaseModel):
    """Request model for assigning channels to a profile."""

    channel_ids: List[str]


class StoryCreate(BaseModel):
    """Request model for creating a story."""

    name: str = Field(..., min_length=1, max_length=100)
    description: Optional[str] = Field(None, max_length=500)


class StoryResponse(BaseModel):
    """Response model for story (list view)."""

    id: str
    name: str
    description: Optional[str]
    created_at: datetime
    updated_at: datetime
    item_count: int = 0

    class Config:
        from_attributes = True


class StoryItemDetail(BaseModel):
    """Detail model for story item with generation info."""

    id: str
    story_id: str
    generation_id: str
    version_id: Optional[str] = None
    start_time_ms: int
    track: int = 0
    trim_start_ms: int = 0
    trim_end_ms: int = 0
    created_at: datetime
    # Generation details
    profile_id: str
    profile_name: str
    text: str
    language: str
    audio_path: str
    duration: float
    seed: Optional[int]
    instruct: Optional[str]
    engine: Optional[str] = None
    volume: float = 1.0
    generation_created_at: datetime
    # Versions available for this generation
    versions: Optional[List["GenerationVersionResponse"]] = None
    active_version_id: Optional[str] = None

    class Config:
        from_attributes = True


class StoryDetailResponse(BaseModel):
    """Response model for story with items."""

    id: str
    name: str
    description: Optional[str]
    created_at: datetime
    updated_at: datetime
    items: List[StoryItemDetail] = []

    class Config:
        from_attributes = True


class StoryItemCreate(BaseModel):
    """Request model for adding a generation to a story."""

    generation_id: str
    start_time_ms: Optional[int] = None  # If not provided, will be calculated automatically
    track: Optional[int] = 0  # Track number (0 = main track)


class StoryItemUpdateTime(BaseModel):
    """Request model for updating a story item's timecode."""

    generation_id: str
    start_time_ms: int = Field(..., ge=0)


class StoryItemBatchUpdate(BaseModel):
    """Request model for batch updating story item timecodes."""

    updates: List[StoryItemUpdateTime]


class StoryItemReorder(BaseModel):
    """Request model for reordering story items."""

    generation_ids: List[str] = Field(..., min_length=1)


class StoryItemMove(BaseModel):
    """Request model for moving a story item (position and/or track)."""

    start_time_ms: int = Field(..., ge=0)
    track: int = 0


class StoryItemTrim(BaseModel):
    """Request model for trimming a story item."""

    trim_start_ms: int = Field(..., ge=0)
    trim_end_ms: int = Field(..., ge=0)


class StoryItemSplit(BaseModel):
    """Request model for splitting a story item."""

    split_time_ms: int = Field(..., ge=0)  # Time within the clip to split at (relative to clip start)


class StoryItemVersionUpdate(BaseModel):
    """Request model for setting a story item's pinned version."""

    version_id: Optional[str] = None  # null = use generation default


class StoryItemVolumeUpdate(BaseModel):
    """Request model for adjusting a story item's playback volume.

    Linear gain. ``1.0`` is the original level, ``0.0`` is silent. Capped
    above 1.0 so a too-aggressive boost can't blow out the mix or clip
    the export.
    """

    volume: float = Field(..., ge=0.0, le=2.0)


class EffectConfig(BaseModel):
    """A single effect in an effects chain."""

    type: str
    enabled: bool = True
    params: dict = Field(default_factory=dict)


class EffectsChain(BaseModel):
    """An ordered list of effects to apply."""

    effects: List[EffectConfig] = Field(default_factory=list)


class EffectPresetCreate(BaseModel):
    """Request model for creating an effect preset."""

    name: str = Field(..., min_length=1, max_length=100)
    description: Optional[str] = Field(None, max_length=500)
    effects_chain: List[EffectConfig]


class EffectPresetUpdate(BaseModel):
    """Request model for updating an effect preset."""

    name: Optional[str] = Field(None, min_length=1, max_length=100)
    description: Optional[str] = None
    effects_chain: Optional[List[EffectConfig]] = None


class EffectPresetResponse(BaseModel):
    """Response model for effect preset."""

    id: str
    name: str
    description: Optional[str] = None
    effects_chain: List[EffectConfig]
    is_builtin: bool = False
    created_at: datetime

    class Config:
        from_attributes = True


class GenerationVersionResponse(BaseModel):
    """Response model for a generation version."""

    id: str
    generation_id: str
    label: str
    audio_path: str
    effects_chain: Optional[List[EffectConfig]] = None
    source_version_id: Optional[str] = None
    is_default: bool
    created_at: datetime

    class Config:
        from_attributes = True


class ApplyEffectsRequest(BaseModel):
    """Request to apply effects to an existing generation."""

    effects_chain: List[EffectConfig]
    source_version_id: Optional[str] = Field(
        None, description="Version to use as source audio (defaults to clean/original)"
    )
    label: Optional[str] = Field(None, max_length=100, description="Label for this version (auto-generated if omitted)")
    set_as_default: bool = Field(default=True, description="Set this version as the default")


class ProfileEffectsUpdate(BaseModel):
    """Request to update the default effects chain on a profile."""

    effects_chain: Optional[List[EffectConfig]] = Field(None, description="Effects chain (null to remove)")


class AvailableEffectParam(BaseModel):
    """Description of a single effect parameter."""

    default: float
    min: float
    max: float
    step: float
    description: str


class AvailableEffect(BaseModel):
    """Description of an available effect type."""

    type: str
    label: str
    description: str
    params: dict  # param_name -> AvailableEffectParam


class AvailableEffectsResponse(BaseModel):
    """Response listing all available effect types."""

    effects: List[AvailableEffect]


# ─── Cloud (backup & sync) ──────────────────────────────────────────────


class CloudLoginStartResponse(BaseModel):
    """Returned when the desktop kicks off browser login. The backend has
    already opened the browser; the URL is included for fallback/debugging."""

    authorize_url: str


class CloudStatusResponse(BaseModel):
    """Current link between this device and a Listenar Cloud account."""

    connected: bool
    device_name: Optional[str] = None
    account_user_id: Optional[str] = None
    key_prefix: Optional[str] = None
    connected_at: Optional[datetime] = None
    dashboard_url: str


# ─── Document reading ───────────────────────────────────────────────────


class DocumentSentence(BaseModel):
    """One speakable sentence inside a document.

    ``text`` is what the engine speaks; ``display_text`` is the original
    wording, kept so the reader can highlight the source faithfully.
    ``translation`` is the sentence in the target language, when the document
    has been translated.
    """

    index: int
    paragraph_index: int
    chunk_index: int
    text: str
    display_text: str
    language: str
    weight: float
    kind: str = "paragraph"
    level: int = 0
    translation: str | None = None


class DocumentChunk(BaseModel):
    """A synthesis unit: one or more consecutive sentences spoken together.

    Chunk boundaries follow paragraph boundaries so prosody never runs across
    two unrelated paragraphs.  ``weight`` is the estimated relative duration,
    used to spread a chunk's real duration across its sentences.

    ``translation`` is the chunk in the target language.  When it is set, it
    is what the engine speaks and what the timings belong to.
    """

    index: int
    first_sentence: int
    last_sentence: int
    text: str
    language: str
    weight: float
    translation: str | None = None

    @property
    def speech_text(self) -> str:
        """The text the engine should speak for this chunk."""
        return self.translation or self.text


class DocumentOutlineEntry(BaseModel):
    """A heading in the document, pointing at the sentence that follows it."""

    level: int
    title: str
    sentence_index: int


class DocumentTranslation(BaseModel):
    """The translation a document is being read in.

    It travels with the session so the reader knows which language the voice
    is speaking and which model produced the words.
    """

    source_language: str | None = None
    target_language: str
    model_name: str
    model_display_name: str = ""


class DocumentSession(BaseModel):
    """A document prepared for reading.

    Contains the sentence queue the highlight follows and the chunk queue the
    engine synthesizes.  Timings are not included here: they only become
    known once a chunk has been spoken.
    """

    doc_id: str
    path: str
    title: str
    language: str
    sentences: list[DocumentSentence]
    chunks: list[DocumentChunk]
    outline: list[DocumentOutlineEntry]
    total_weight: float
    char_count: int
    translation: DocumentTranslation | None = None


class DocumentExtractRequest(BaseModel):
    """Request to open a document for reading."""

    path: str


class DocumentSpeakRequest(BaseModel):
    """Request to synthesize one chunk of a document."""

    doc_id: str
    chunk_index: int
    profile_id: str | None = None
    engine: str | None = None
    model_size: str | None = None
    language: str | None = None
    seed: int | None = None
    instruct: str | None = Field(None, max_length=500)
    pitch: float | None = Field(None, ge=-12.0, le=12.0)
    normalize: bool = True


class DocumentSentenceTiming(BaseModel):
    """Where one sentence sits inside a chunk's audio."""

    index: int
    start_ms: int
    end_ms: int


class DocumentSpeakResponse(BaseModel):
    """A synthesized chunk plus the sentence timings inside it."""

    chunk_index: int
    audio_path: str | None = None
    duration_ms: int
    sample_rate: int
    timings: list[DocumentSentenceTiming]


class DocumentProgressRequest(BaseModel):
    """Request to persist reading position and per-document preferences."""

    doc_id: str
    sentence_index: int = 0
    offset_ms: int = 0
    total_duration_ms: int | None = None
    profile_id: str | None = None
    rate: float | None = None
    pitch: float | None = None
    volume: float | None = None
    customized: bool | None = None


class DocumentRecordResponse(BaseModel):
    """One entry of the reading history."""

    doc_id: str
    path: str
    title: str
    language: str
    sentence_index: int
    offset_ms: int
    total_duration_ms: int
    profile_id: str | None = None
    rate: float | None = None
    pitch: float | None = None
    volume: float | None = None
    customized: bool = False
    last_opened_at: datetime

    class Config:
        from_attributes = True


class DocumentHistoryResponse(BaseModel):
    """The reading history, newest first."""

    documents: list[DocumentRecordResponse]


class SnippetCreateRequest(BaseModel):
    """Request to capture an excerpt of a document.

    The excerpt is defined by the sentences it covers; the millisecond range
    records where it sat in the audio, which is what the reader saw when they
    pressed the capture shortcut.
    """

    doc_id: str
    start_sentence: int = Field(0, ge=0)
    end_sentence: int = Field(0, ge=0)
    start_ms: int = Field(0, ge=0)
    end_ms: int = Field(0, ge=0)
    voice_profile: str | None = None
    rate: float | None = Field(None, gt=0.0, le=4.0)


class SnippetResponse(BaseModel):
    """One captured excerpt."""

    id: str
    doc_id: str | None = None
    source_title: str
    file_path: str
    start_sentence: int
    end_sentence: int
    start_ms: int
    end_ms: int
    title: str
    preview: str
    voice_profile: str | None = None
    rate: float | None = None
    created_at: datetime

    class Config:
        from_attributes = True


class SnippetListResponse(BaseModel):
    """The captured excerpts, newest first."""

    snippets: list[SnippetResponse]


class SnippetTreeNode(BaseModel):
    """A source document and the excerpts taken from it."""

    source_title: str
    doc_id: str | None = None
    snippets: list[SnippetResponse]


class DocumentExportRequest(BaseModel):
    """Request to turn a document into an MP3 file in the background.

    The same voice settings the reader uses are accepted here, so the
    finished file sounds like the document was read aloud.
    """

    doc_id: str
    profile_id: str | None = None
    engine: str | None = None
    model_size: str | None = None
    language: str | None = None
    seed: int | None = None
    instruct: str | None = Field(None, max_length=500)
    pitch: float | None = Field(None, ge=-12.0, le=12.0)
    normalize: bool = True
    # When set, the document is translated first and the translation is what
    # gets spoken.
    translate: bool = False
    translation_model: str | None = Field(None, max_length=100)
    translation_source: str | None = Field(None, max_length=10)
    translation_target: str | None = Field(None, max_length=10)


class DocumentExportJob(BaseModel):
    """One background export and how far it has come.

    ``status`` is one of ``pending``, ``running``, ``done``, ``failed`` or
    ``cancelled``.  ``progress`` counts the chunks that have been spoken,
    from 0 to 1.
    """

    id: str
    doc_id: str
    title: str
    status: str
    progress: float = 0.0
    completed_chunks: int = 0
    total_chunks: int = 0
    created_at: str
    finished_at: str | None = None
    error: str | None = None
    audio_name: str | None = None
    audio_size: int | None = None
    duration_ms: int | None = None
    profile_id: str | None = None
    engine: str | None = None


class DocumentExportListResponse(BaseModel):
    """The export jobs, newest first."""

    jobs: list[DocumentExportJob]


# ─── Translation ─────────────────────────────────────────────────────────


class TranslationModelInfo(BaseModel):
    """One model that can translate.

    ``source_language`` and ``target_language`` are empty for a model that
    translates any pair.  ``shared_with`` names the other list the model also
    appears in -- a Qwen3 LLM shows up under the language models and under the
    translation models, and one download serves both.
    """

    model_name: str
    display_name: str
    engine: str
    family: str
    hf_repo_id: str | None = None
    model_size: str | None = None
    source_language: str | None = None
    target_language: str | None = None
    size_mb: int = 0
    downloaded: bool = False
    loading: bool = False
    shared_with: str | None = None


class TranslationPairInfo(BaseModel):
    """One language pair that can be translated, and the model that does it."""

    source_language: str
    target_language: str
    model_name: str
    downloaded: bool = False


class TranslationModelListResponse(BaseModel):
    """The models that can translate, plus the language pairs they cover."""

    models: list[TranslationModelInfo]
    pairs: list[TranslationPairInfo]


class TranslationRequest(BaseModel):
    """Request to translate a piece of text."""

    text: str = Field(..., min_length=1, max_length=20000)
    model_name: str = Field(..., min_length=1, max_length=100)
    source_language: str | None = Field(None, max_length=10)
    target_language: str = Field(..., min_length=1, max_length=10)


class TranslationResponse(BaseModel):
    """The translated text."""

    translation: str
    model_name: str
    source_language: str | None = None
    target_language: str


class DocumentTranslateRequest(BaseModel):
    """Request to translate a whole document.

    The translation is attached to the open session, so the reader speaks the
    translation from the next chunk on and the captured excerpts can show
    both languages.
    """

    doc_id: str
    model_name: str = Field(..., min_length=1, max_length=100)
    source_language: str | None = Field(None, max_length=10)
    target_language: str = Field(..., min_length=1, max_length=10)
