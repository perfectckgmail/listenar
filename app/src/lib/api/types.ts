// API Types matching backend Pydantic models
import type { GenerationLanguageCode, LanguageCode } from '@/lib/constants/languages';

export type VoiceType = 'cloned' | 'preset' | 'designed';

export interface VoiceProfileCreate {
  name: string;
  description?: string;
  language: LanguageCode;
  voice_type?: VoiceType;
  preset_engine?: string;
  preset_voice_id?: string;
  design_prompt?: string;
  default_engine?: string;
  /** Free-form character prompt used by compose and the `/generate` personality-rewrite path. */
  personality?: string;
}

export interface VoiceProfileResponse {
  id: string;
  name: string;
  description?: string;
  language: string;
  avatar_path?: string;
  effects_chain?: EffectConfig[];
  voice_type: VoiceType;
  preset_engine?: string;
  preset_voice_id?: string;
  design_prompt?: string;
  default_engine?: string;
  personality?: string | null;
  /** The languages this voice can read. */
  speaks_languages?: string[];
  generation_count: number;
  sample_count: number;
  created_at: string;
  updated_at: string;
}

/** Response returned by /profiles/{id}/compose. */
export interface PersonalityTextResponse {
  text: string;
  model_size: string;
}

export interface PresetVoice {
  voice_id: string;
  name: string;
  gender: 'male' | 'female';
  language: string;
}

export interface ProfileSampleCreate {
  reference_text: string;
}

export interface ProfileSampleResponse {
  id: string;
  profile_id: string;
  audio_path: string;
  reference_text: string;
}

export interface EffectConfig {
  type: string;
  enabled: boolean;
  params: Record<string, number>;
}

export interface GenerationRequest {
  profile_id: string;
  text: string;
  /** "auto" lets the engine work the language out per part of the text. */
  language: GenerationLanguageCode;
  seed?: number;
  model_size?: '1.7B' | '0.6B' | '1B' | '3B';
  engine?:
    | 'qwen'
    | 'qwen_custom_voice'
    | 'qwen_voice_design'
    | 'luxtts'
    | 'chatterbox'
    | 'chatterbox_turbo'
    | 'tada'
    | 'kokoro'
    | 'omnivoice';
  instruct?: string;
  /** When true and the profile has a personality prompt, input text is rewritten in-character before TTS. */
  personality?: boolean;
  max_chunk_chars?: number;
  crossfade_ms?: number;
  normalize?: boolean;
  effects_chain?: EffectConfig[];
  /** The language the text was written in when it was translated first. */
  translated_from?: string;
  /** The wording before the translation, so the history can show both. */
  original_text?: string;
}

export interface GenerationVersionResponse {
  id: string;
  generation_id: string;
  label: string;
  audio_path: string;
  effects_chain?: EffectConfig[];
  source_version_id?: string;
  is_default: boolean;
  created_at: string;
}

export interface GenerationResponse {
  id: string;
  profile_id: string;
  text: string;
  language: string;
  audio_path?: string;
  duration?: number;
  seed?: number;
  instruct?: string;
  engine?: string;
  model_size?: string;
  status: 'loading_model' | 'generating' | 'completed' | 'failed';
  error?: string;
  is_favorited?: boolean;
  /** Where the text came from — "translated" for a text that was translated first. */
  source?: string;
  /** The language the text was written in when it was translated first. */
  translated_from?: string;
  /** The wording before the translation, so the history can show both. */
  original_text?: string;
  created_at: string;
  versions?: GenerationVersionResponse[];
  active_version_id?: string;
}

export interface HistoryQuery {
  profile_id?: string;
  search?: string;
  limit?: number;
  offset?: number;
}

export interface HistoryResponse extends GenerationResponse {
  profile_name: string;
  versions?: GenerationVersionResponse[];
  active_version_id?: string;
}

export interface HistoryListResponse {
  items: HistoryResponse[];
  total: number;
}

export type WhisperModelSize = 'base' | 'small' | 'medium' | 'large' | 'turbo';

export type Qwen3ModelSize = '0.6B' | '1.7B' | '4B';

export type CaptureSource = 'dictation' | 'recording' | 'file';

/**
 * Snapshot of the accessibility-focused UI element at chord-start. Emitted
 * from Rust as part of the ``dictate:start`` payload so the frontend can
 * pass it back to ``paste_final_text`` once the final text is ready.
 */
export interface FocusSnapshot {
  pid: number;
  bundle_id: string | null;
  role: string | null;
}

export interface RefinementFlags {
  smart_cleanup: boolean;
  self_correction: boolean;
  preserve_technical: boolean;
}

export interface CaptureResponse {
  id: string;
  audio_path: string;
  source: CaptureSource;
  language?: string | null;
  duration_ms?: number | null;
  transcript_raw: string;
  transcript_refined?: string | null;
  /** The transcript in the language the reader asked for, when translated. */
  transcript_translated?: string | null;
  stt_model?: string | null;
  llm_model?: string | null;
  translation_model?: string | null;
  translation_source?: string | null;
  translation_target?: string | null;
  refinement_flags?: RefinementFlags | null;
  created_at: string;
}

export interface CaptureListResponse {
  items: CaptureResponse[];
  total: number;
}

/**
 * Response of ``POST /captures``. Adds ``auto_refine`` and ``allow_auto_paste``
 * — the server's current settings captured at request time — so the client
 * can decide whether to chain a refine call and whether to fire the
 * synthetic-paste pipeline without relying on its own (possibly stale) copy
 * of capture_settings.
 */
export interface CaptureCreateResponse extends CaptureResponse {
  auto_refine: boolean;
  allow_auto_paste: boolean;
}

export interface CaptureRefineRequest {
  flags?: RefinementFlags;
  model_size?: Qwen3ModelSize;
}

export interface CaptureRetranscribeRequest {
  model?: WhisperModelSize;
  language?: LanguageCode;
}

export interface CaptureSettings {
  stt_model: WhisperModelSize;
  language: string;
  auto_refine: boolean;
  llm_model: Qwen3ModelSize;
  smart_cleanup: boolean;
  self_correction: boolean;
  preserve_technical: boolean;
  allow_auto_paste: boolean;
  default_playback_voice_id: string | null;
  /** Whether the global keyboard hotkey is armed. Off by default — turning
   *  this on triggers the macOS Input Monitoring TCC prompt. */
  hotkey_enabled: boolean;
  /** keytap key names. Defaults are platform-specific right-hand modifiers. */
  chord_push_to_talk_keys: string[];
  /** keytap key names. Toggle adds Space to the platform-specific PTT chord. */
  chord_toggle_to_talk_keys: string[];
  /** keytap key names for the reader's capture chord. */
  chord_capture_snippet_keys: string[];
  /**
   * Whether the reader's capture chord is armed. Independent from
   * ``hotkey_enabled`` because the snippet chord needs none of the dictation
   * models — a reader-only install can capture passages without Whisper.
   */
  snippet_capture_enabled: boolean;
  /** How many seconds back the capture chord reaches when keeping a passage. */
  snippet_rewind_seconds: number;
  /**
   * Optional OpenAI-compatible endpoint that overrides the built-in Qwen3
   * LLM for refinement / personality rewriting. When set, backend calls hit
   * `POST {custom_llm_endpoint}/chat/completions` with the model named by
   * ``custom_llm_model``; leaving it null keeps the on-device Qwen path.
   */
  custom_llm_endpoint: string | null;
  custom_llm_model: string | null;
  /**
   * Whether a custom LLM API key is currently stored on the server. The raw
   * key value never rides the response — this flag replaces it — so the
   * settings UI can show a "Configured" indicator without letting the
   * frontend rehydrate the secret into state or leak it to a browser cache.
   * Writes still go through ``CaptureSettingsUpdate.custom_llm_api_key``.
   */
  custom_llm_api_key_configured: boolean;
}

export type CaptureSettingsUpdate = Partial<
  Omit<CaptureSettings, 'custom_llm_api_key_configured'>
> & {
  /** Write-only: setting this to a non-empty string stores it, ``null`` clears it. */
  custom_llm_api_key?: string | null;
};

/**
 * One row in the dictation readiness checklist. ``model_name`` is the
 * canonical id understood by ``POST /models/download`` so the UI can wire a
 * one-click "Download" button without a second lookup.
 */
export interface ModelReadiness {
  ready: boolean;
  model_name: string;
  display_name: string;
  size: string;
  size_mb?: number | null;
}

/** Backend half of the dictation readiness check. The frontend combines this
 *  with TCC permission state into the full checklist used by useDictationReadiness. */
export interface CaptureReadinessResponse {
  stt: ModelReadiness;
  llm: ModelReadiness;
}

export interface GenerationSettings {
  max_chunk_chars: number;
  crossfade_ms: number;
  normalize_audio: boolean;
  autoplay_on_generate: boolean;
}

export type GenerationSettingsUpdate = Partial<GenerationSettings>;

export interface TranscriptionRequest {
  language?: LanguageCode;
  model?: WhisperModelSize;
}

export interface TranscriptionResponse {
  text: string;
  duration: number;
}

export interface HealthResponse {
  status: string;
  model_loaded: boolean;
  model_downloaded?: boolean;
  model_size?: string;
  gpu_available: boolean;
  gpu_type?: string;
  vram_used_mb?: number;
  backend_type?: string;
  backend_variant?: string; // "cpu", "cuda", or "rocm"
  supports_rocm?: boolean; // AMD GPU on Windows or Linux (/dev/kfd) — the ROCm backend is applicable
  cloud_enabled?: boolean; // LISTENAR_CLOUD_ENABLED on the backend — show the Cloud section
}

export interface CudaDownloadProgress {
  model_name: string;
  current: number;
  total: number;
  progress: number;
  filename?: string;
  status: 'downloading' | 'extracting' | 'complete' | 'error';
  timestamp: string;
  error?: string;
}

export interface CudaStatus {
  available: boolean; // CUDA binary exists on disk
  active: boolean; // Currently running the CUDA binary
  binary_path: string | null;
  cuda_libs_version: string | null;
  download_supported: boolean; // Platform has a matching release asset
  unsupported_reason: string | null;
  downloading: boolean; // Download in progress
  download_progress?: CudaDownloadProgress;
}

export interface RocmDownloadProgress {
  model_name: string;
  current: number;
  total: number;
  progress: number;
  filename?: string;
  status: 'downloading' | 'extracting' | 'complete' | 'error';
  timestamp: string;
  error?: string;
}

export interface RocmStatus {
  available: boolean; // ROCm binary exists on disk
  active: boolean; // Currently running the ROCm binary
  binary_path?: string;
  rocm_libs_version?: string;
  downloading: boolean; // Download in progress
  download_progress?: RocmDownloadProgress;
}

export interface ModelProgress {
  model_name: string;
  current: number;
  total: number;
  progress: number;
  filename?: string;
  status: 'downloading' | 'extracting' | 'complete' | 'error';
  timestamp: string;
  error?: string;
  error_code?: string;
}

export interface ModelStatus {
  model_name: string;
  display_name: string;
  hf_repo_id?: string; // HuggingFace repository ID
  downloaded: boolean;
  downloading: boolean; // True if download is in progress
  size_mb?: number;
  loaded: boolean;
}

export interface HuggingFaceModelInfo {
  id: string;
  author: string;
  lastModified: string;
  pipeline_tag?: string;
  library_name?: string;
  downloads: number;
  likes: number;
  tags: string[];
  cardData?: {
    license?: string;
    language?: string[];
    pipeline_tag?: string;
  };
}

export interface ModelStatusListResponse {
  models: ModelStatus[];
}

export interface CacheItem {
  /** One pile of files that can be reclaimed. */
  category: string;
  name: string;
  path: string;
  size_mb: number;
}

export interface CacheUsageResponse {
  items: CacheItem[];
  total_mb: number;
}

export interface CacheCleanupResponse {
  items: CacheItem[];
  freed_mb: number;
  removed: number;
}

export interface ModelDownloadRequest {
  model_name: string;
}

export interface ActiveDownloadTask {
  model_name: string;
  status: string;
  started_at: string;
  error?: string;
  error_code?: string;
  progress?: number; // 0-100 percentage
  current?: number; // bytes downloaded
  total?: number; // total bytes
  filename?: string; // current file being downloaded
}

export interface ActiveGenerationTask {
  task_id: string;
  profile_id: string;
  text_preview: string;
  started_at: string;
}

export interface ActiveTasksResponse {
  downloads: ActiveDownloadTask[];
  generations: ActiveGenerationTask[];
}

export interface StoryCreate {
  name: string;
  description?: string;
}

export interface StoryResponse {
  id: string;
  name: string;
  description?: string;
  created_at: string;
  updated_at: string;
  item_count: number;
}

export type GenerationExportFormat = 'wav' | 'mp3';
export type StoryExportFormat = 'wav' | 'mp3' | 'm4b';

export interface StoryItemDetail {
  id: string;
  story_id: string;
  generation_id: string;
  version_id?: string;
  start_time_ms: number;
  track: number;
  trim_start_ms: number;
  trim_end_ms: number;
  created_at: string;
  profile_id: string;
  profile_name: string;
  text: string;
  language: string;
  audio_path: string;
  duration: number;
  seed?: number;
  instruct?: string;
  engine?: string;
  volume: number;
  generation_created_at: string;
  versions?: GenerationVersionResponse[];
  active_version_id?: string;
}

export interface StoryItemVolumeUpdate {
  volume: number;
}

export interface StoryItemVersionUpdate {
  version_id: string | null;
}

export interface StoryDetailResponse {
  id: string;
  name: string;
  description?: string;
  created_at: string;
  updated_at: string;
  items: StoryItemDetail[];
}

export interface StoryItemCreate {
  generation_id: string;
  start_time_ms?: number;
  track?: number;
}

export interface StoryItemUpdateTime {
  generation_id: string;
  start_time_ms: number;
}

export interface StoryItemBatchUpdate {
  updates: StoryItemUpdateTime[];
}

export interface StoryItemReorder {
  generation_ids: string[];
}

export interface StoryItemMove {
  start_time_ms: number;
  track: number;
}

export interface StoryItemTrim {
  trim_start_ms: number;
  trim_end_ms: number;
}

export interface StoryItemSplit {
  split_time_ms: number;
}

// Effects

export interface EffectPresetResponse {
  id: string;
  name: string;
  description?: string;
  effects_chain: EffectConfig[];
  is_builtin: boolean;
  created_at: string;
}

export interface EffectPresetCreate {
  name: string;
  description?: string;
  effects_chain: EffectConfig[];
}

export interface EffectPresetUpdate {
  name?: string;
  description?: string;
  effects_chain?: EffectConfig[];
}

export interface AvailableEffectParam {
  default: number;
  min: number;
  max: number;
  step: number;
  description: string;
}

export interface AvailableEffect {
  type: string;
  label: string;
  description: string;
  params: Record<string, AvailableEffectParam>;
}

export interface AvailableEffectsResponse {
  effects: AvailableEffect[];
}

export interface ApplyEffectsRequest {
  effects_chain: EffectConfig[];
  source_version_id?: string;
  label?: string;
  set_as_default?: boolean;
}

/* ─── MCP ─────────────────────────────────────────────────────────────── */

export interface MCPClientBinding {
  client_id: string;
  label: string | null;
  profile_id: string | null;
  default_engine: string | null;
  default_personality: boolean;
  last_seen_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface MCPClientBindingUpsert {
  client_id: string;
  label?: string | null;
  profile_id?: string | null;
  default_engine?: string | null;
  default_personality?: boolean;
}

export interface MCPClientBindingListResponse {
  items: MCPClientBinding[];
}

/* ─── Cloud (backup & sync) ───────────────────────────────────────────── */

export interface CloudLoginStartResponse {
  authorize_url: string;
}

export interface CloudStatus {
  connected: boolean;
  device_name: string | null;
  account_user_id: string | null;
  key_prefix: string | null;
  connected_at: string | null;
  dashboard_url: string;
}

/* ─── Document reading ─────────────────────────────────────────────────── */

export interface DocumentSentence {
  index: number;
  paragraph_index: number;
  chunk_index: number;
  /** What the engine speaks. */
  text: string;
  /** The original wording, kept so the reader shows the source faithfully. */
  display_text: string;
  language: string;
  weight: number;
  /** Block kind: heading, paragraph, list_item or quote. */
  kind: string;
  /** Heading depth (1-6); zero for other kinds. */
  level: number;
  /** The sentence in the target language, when the document was translated. */
  translation?: string | null;
}

export interface DocumentChunk {
  index: number;
  first_sentence: number;
  last_sentence: number;
  text: string;
  language: string;
  weight: number;
  /** The chunk in the target language, when the document was translated. */
  translation?: string | null;
}

export interface DocumentOutlineEntry {
  level: number;
  title: string;
  sentence_index: number;
}

/** The translation a document is being read in. */
export interface DocumentTranslation {
  source_language?: string | null;
  target_language: string;
  model_name: string;
  model_display_name?: string;
}

export interface DocumentSession {
  doc_id: string;
  path: string;
  title: string;
  language: string;
  sentences: DocumentSentence[];
  chunks: DocumentChunk[];
  outline: DocumentOutlineEntry[];
  total_weight: number;
  char_count: number;
  translation?: DocumentTranslation | null;
}

export interface DocumentSentenceTiming {
  index: number;
  start_ms: number;
  end_ms: number;
}

/** A synthesized chunk: the audio plus where each sentence sits inside it. */
export interface DocumentChunkAudio {
  chunkIndex: number;
  durationMs: number;
  sampleRate: number;
  timings: DocumentSentenceTiming[];
  buffer: AudioBuffer;
}

export interface DocumentRecord {
  doc_id: string;
  path: string;
  title: string;
  language: string;
  sentence_index: number;
  offset_ms: number;
  total_duration_ms: number;
  profile_id?: string | null;
  rate?: number | null;
  pitch?: number | null;
  volume?: number | null;
  customized: boolean;
  last_opened_at: string;
}

export interface DocumentProgressUpdate {
  doc_id: string;
  sentence_index?: number;
  offset_ms?: number;
  total_duration_ms?: number;
  profile_id?: string | null;
  rate?: number | null;
  pitch?: number | null;
  volume?: number | null;
  customized?: boolean | null;
}

export interface Snippet {
  id: string;
  doc_id?: string | null;
  source_title: string;
  file_path: string;
  start_sentence: number;
  end_sentence: number;
  start_ms: number;
  end_ms: number;
  title: string;
  preview: string;
  voice_profile?: string | null;
  rate?: number | null;
  created_at: string;
}

export interface SnippetCreateRequest {
  doc_id: string;
  start_sentence: number;
  end_sentence: number;
  start_ms: number;
  end_ms: number;
  voice_profile?: string | null;
  rate?: number | null;
}

export interface DocumentHistoryResponse {
  documents: DocumentRecord[];
}

export interface SnippetListResponse {
  snippets: Snippet[];
}

/** How far a background export has come. */
export type DocumentExportStatus = 'pending' | 'running' | 'done' | 'failed' | 'cancelled';

export interface DocumentExportJob {
  id: string;
  doc_id: string;
  title: string;
  status: DocumentExportStatus;
  /** How far the job has come, from 0 to 1. */
  progress: number;
  completed_chunks: number;
  total_chunks: number;
  created_at: string;
  finished_at?: string | null;
  error?: string | null;
  /** The name of the finished file, e.g. "设计说明.mp3". */
  audio_name?: string | null;
  audio_size?: number | null;
  duration_ms?: number | null;
  profile_id?: string | null;
  engine?: string | null;
}

export interface DocumentExportRequest {
  doc_id: string;
  profile_id?: string | null;
  engine?: string | null;
  model_size?: string | null;
  language?: string | null;
  seed?: number | null;
  instruct?: string | null;
  pitch?: number | null;
  normalize?: boolean;
  /** Translate the document first and speak the translation. */
  translate?: boolean;
  translation_model?: string | null;
  translation_source?: string | null;
  translation_target?: string | null;
}

export interface DocumentExportListResponse {
  jobs: DocumentExportJob[];
}

/* ─── Translation ───────────────────────────────────────────────────────── */

/** One model that can translate. */
export interface TranslationModelInfo {
  model_name: string;
  display_name: string;
  engine: string;
  /** "marian" for a single-pair model, "qwen3" for the multilingual one. */
  family: string;
  hf_repo_id?: string | null;
  model_size?: string | null;
  /** Empty for a model that translates any pair. */
  source_language?: string | null;
  /** Empty for a model that translates any pair. */
  target_language?: string | null;
  size_mb: number;
  downloaded: boolean;
  loading: boolean;
  /** The other list this model also appears in, e.g. "llm". */
  shared_with?: string | null;
}

/** One language pair that can be translated. */
export interface TranslationPairInfo {
  source_language: string;
  target_language: string;
  model_name: string;
  downloaded: boolean;
}

export interface TranslationModelListResponse {
  models: TranslationModelInfo[];
  pairs: TranslationPairInfo[];
}

export interface TranslationRequest {
  text: string;
  model_name: string;
  source_language?: string | null;
  target_language: string;
}

export interface TranslationResponse {
  translation: string;
  model_name: string;
  source_language?: string | null;
  target_language: string;
}

export interface DocumentTranslateRequest {
  doc_id: string;
  model_name: string;
  source_language?: string | null;
  target_language: string;
}

export interface CaptureTranslateRequest {
  model_name: string;
  source_language?: string | null;
  target_language: string;
}

export interface MemoryPressure {
  free_percent: number | null;
  swap_used_mb: number | null;
  verdict: 'ok' | 'warning' | 'critical' | 'unknown';
  system: string;
}
