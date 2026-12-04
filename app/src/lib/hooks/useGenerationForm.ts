import { zodResolver } from '@hookform/resolvers/zod';
import { useQueryClient } from '@tanstack/react-query';
import { useCallback, useEffect, useRef, useState } from 'react';
import { useForm } from 'react-hook-form';
import { useTranslation } from 'react-i18next';
import * as z from 'zod';
import { useToast } from '@/components/ui/use-toast';
import { apiClient } from '@/lib/api/client';
import type { EffectConfig, VoiceProfileResponse } from '@/lib/api/types';
import {
  applyEngineSelection,
  engineSupportsInstruct,
  getAvailableOptions,
} from '@/lib/constants/engines';
import { AUTO_LANGUAGE, LANGUAGE_CODES, type LanguageCode } from '@/lib/constants/languages';
import { useGeneration } from '@/lib/hooks/useGeneration';
import { useModelDownloadToast } from '@/lib/hooks/useModelDownloadToast';
import { useProfiles } from '@/lib/hooks/useProfiles';
import { useGenerationSettings } from '@/lib/hooks/useSettings';
import { useGenerationStore } from '@/stores/generationStore';
import { useUIStore } from '@/stores/uiStore';

const generationSchema = z.object({
  text: z.string().min(1, '').max(50000),
  language: z.union([
    z.enum(LANGUAGE_CODES as [LanguageCode, ...LanguageCode[]]),
    z.literal(AUTO_LANGUAGE),
  ]),
  seed: z.number().int().optional(),
  modelSize: z.enum(['1.7B', '0.6B', '1B', '3B']).optional(),
  instruct: z.string().max(500).optional(),
  engine: z
    .enum([
      'qwen',
      'qwen_custom_voice',
      'qwen_voice_design',
      'luxtts',
      'chatterbox',
      'chatterbox_turbo',
      'tada',
      'kokoro',
      'omnivoice',
    ])
    .optional(),
  personality: z.boolean().optional(),
});

export type GenerationFormValues = z.infer<typeof generationSchema>;

/** A model that is on the disk and could read the text instead. */
export interface LocalModelOption {
  /** The value the engine picker uses, e.g. "qwen:0.6B". */
  value: string;
  /** The name shown to the reader. */
  label: string;
  /** The id the backend knows the model by. */
  modelName: string;
}

/** A model that has to be fetched before the text can be read. */
export interface MissingModelPrompt {
  /** The id of the model that is not on the disk. */
  modelName: string;
  /** Its name, as the reader knows it. */
  displayName: string;
  /** How much disk space it needs. */
  sizeMb?: number;
  /** The models that are on the disk and could read the text instead. */
  alternatives: LocalModelOption[];
}

interface UseGenerationFormOptions {
  onSuccess?: (generationId: string) => void;
  defaultValues?: Partial<GenerationFormValues>;
  getEffectsChain?: () => EffectConfig[] | undefined;
  /**
   * The language the text was written in when it was translated first.
   *
   * It is not a field of the form: the wording in the box is the
   * translation, so where it came from is kept beside it.
   */
  getTranslationOrigin?: () => string | undefined;
  /**
   * The wording before the translation.
   *
   * Like the language it is not a field of the form, and it travels with the
   * generation so the history can show the reader the original next to the
   * translation.
   */
  getOriginalText?: () => string | undefined;
}

/**
 * The model an engine reads the text with, and the name it is known by.
 *
 * @param engine The engine that was picked.
 * @param modelSize The size of the model, for the engines that have more
 *   than one.
 *
 * @returns The id the backend uses and the name the reader sees.
 */
export function resolveModelForEngine(
  engine: string,
  modelSize?: string,
): { modelName: string; displayName: string } {
  if (engine === 'luxtts') return { modelName: 'luxtts', displayName: 'LuxTTS' };
  if (engine === 'chatterbox') {
    return { modelName: 'chatterbox-tts', displayName: 'Chatterbox TTS' };
  }
  if (engine === 'chatterbox_turbo') {
    return { modelName: 'chatterbox-turbo', displayName: 'Chatterbox Turbo' };
  }
  if (engine === 'tada') {
    return modelSize === '3B'
      ? { modelName: 'tada-3b-ml', displayName: 'TADA 3B Multilingual' }
      : { modelName: 'tada-1b', displayName: 'TADA 1B' };
  }
  if (engine === 'kokoro') return { modelName: 'kokoro', displayName: 'Kokoro 82M' };
  if (engine === 'qwen_voice_design') {
    return { modelName: 'qwen-voice-design-1.7B', displayName: 'Qwen VoiceDesign 1.7B' };
  }
  if (engine === 'omnivoice') return { modelName: 'omnivoice', displayName: 'OmniVoice' };
  if (engine === 'qwen_custom_voice') {
    return modelSize === '1.7B'
      ? { modelName: 'qwen-custom-voice-1.7B', displayName: 'Qwen CustomVoice 1.7B' }
      : { modelName: 'qwen-custom-voice-0.6B', displayName: 'Qwen CustomVoice 0.6B' };
  }
  return modelSize === '1.7B'
    ? { modelName: 'qwen-tts-1.7B', displayName: 'Qwen TTS 1.7B' }
    : { modelName: 'qwen-tts-0.6B', displayName: 'Qwen TTS 0.6B' };
}

/**
 * The models that are on the disk and could read the text instead.
 *
 * Only the ones the voice can be read with are offered: a voice that was
 * built for one engine cannot be read by another.
 *
 * @param models The models the backend knows about.
 * @param profile The voice the text is to be read with.
 *
 * @returns The models that are ready to be used.
 */
function localModelOptions(
  models: { model_name: string; downloaded: boolean }[],
  profile?: VoiceProfileResponse | null,
): LocalModelOption[] {
  const ready = new Set(
    models.filter((model) => model.downloaded).map((model) => model.model_name),
  );
  return getAvailableOptions(profile)
    .filter((option) => ready.has(option.modelName))
    .map((option) => ({
      value: option.value,
      label: option.label,
      modelName: option.modelName,
    }));
}

export function useGenerationForm(options: UseGenerationFormOptions = {}) {
  const { t } = useTranslation();
  const { toast } = useToast();
  const queryClient = useQueryClient();
  const generation = useGeneration();
  const { data: profiles } = useProfiles();
  const addPendingGeneration = useGenerationStore((state) => state.addPendingGeneration);
  const { settings: genSettings } = useGenerationSettings();
  const maxChunkChars = genSettings?.max_chunk_chars ?? 800;
  const crossfadeMs = genSettings?.crossfade_ms ?? 50;
  const normalizeAudio = genSettings?.normalize_audio ?? true;
  const selectedEngine = useUIStore((state) => state.selectedEngine);
  const setSelectedProfileId = useUIStore((state) => state.setSelectedProfileId);
  const [downloadingModelName, setDownloadingModelName] = useState<string | null>(null);
  const [downloadingDisplayName, setDownloadingDisplayName] = useState<string | null>(null);
  const [missingModel, setMissingModel] = useState<MissingModelPrompt | null>(null);
  // The work that waits for the reader to say what to do about a model that
  // is not on the disk.
  const pendingRunRef = useRef<{ data: GenerationFormValues; profileId: string } | null>(null);

  const form = useForm<GenerationFormValues>({
    resolver: zodResolver(generationSchema),
    defaultValues: {
      text: '',
      // Automatic by default: the engine decides how to read each part of the
      // text, so Chinese paragraphs with English product names come out right.
      language: AUTO_LANGUAGE,
      seed: undefined,
      modelSize: '0.6B',
      instruct: '',
      engine: (selectedEngine as GenerationFormValues['engine']) || 'qwen',
      personality: false,
      ...options.defaultValues,
    },
  });

  /**
   * Read the text out loud.
   *
   * The work is kept apart from the check that comes before it, because it
   * may have to run twice: once now, and once more after the reader has
   * dealt with a model that is not on the disk.
   */
  async function startGeneration(data: GenerationFormValues, profileId: string): Promise<void> {
    try {
      const engine = data.engine || 'qwen';
      const hasModelSizes =
        engine === 'qwen' || engine === 'qwen_custom_voice' || engine === 'tada';
      const supportsInstruct = engineSupportsInstruct(engine);
      const effectsChain = options.getEffectsChain?.();
      // This now returns immediately with status="generating"
      const result = await generation.mutateAsync({
        profile_id: profileId,
        text: data.text,
        language: data.language,
        seed: data.seed,
        model_size: hasModelSizes ? data.modelSize : undefined,
        engine,
        instruct: supportsInstruct ? data.instruct || undefined : undefined,
        personality: data.personality || undefined,
        max_chunk_chars: maxChunkChars,
        crossfade_ms: crossfadeMs,
        normalize: normalizeAudio,
        effects_chain: effectsChain?.length ? effectsChain : undefined,
        // A text that was translated before it was read says where it came
        // from, so the history can mark it as a translation, and it keeps the
        // original wording so the reader can still read that.
        translated_from: options.getTranslationOrigin?.(),
        original_text: options.getOriginalText?.(),
      });

      // Track this generation for SSE status updates
      addPendingGeneration(result.id);

      // Reset form immediately — user can start typing again
      form.reset({
        text: '',
        language: data.language,
        seed: undefined,
        modelSize: data.modelSize,
        instruct: '',
        engine: data.engine,
        personality: data.personality,
      });
      options.onSuccess?.(result.id);
    } catch (error) {
      const message = error instanceof Error ? error.message : 'Failed to generate audio';
      // The backend answers 404 when the voice behind the id is gone -- the
      // cached profile list can still be stale, so the check above misses it.
      // Say what happened in words the user can act on, and drop the dead id
      // so the next attempt picks a voice that exists.
      if (message.includes('Profile not found')) {
        setSelectedProfileId(null);
        // The cached list still lists the deleted voice, so refresh it --
        // the selection guard then falls back to a voice that exists.
        queryClient.invalidateQueries({ queryKey: ['profiles'] });
        toast({
          title: t('generation.profile.missingTitle'),
          description: t('generation.profile.missingDescription'),
          variant: 'destructive',
        });
        return;
      }
      toast({
        title: 'Generation failed',
        description: message,
        variant: 'destructive',
      });
    } finally {
      setDownloadingModelName(null);
      setDownloadingDisplayName(null);
    }
  }

  // The download toast watches the progress, so the callback that continues
  // the work has to keep the same identity -- otherwise the progress
  // connection would be opened again on every render.
  const startGenerationRef = useRef(startGeneration);
  useEffect(() => {
    startGenerationRef.current = startGeneration;
  });

  const handleDownloadComplete = useCallback(() => {
    setDownloadingModelName(null);
    setDownloadingDisplayName(null);
    const pending = pendingRunRef.current;
    if (!pending) return;
    pendingRunRef.current = null;
    void startGenerationRef.current(form.getValues(), pending.profileId);
  }, [form]);

  const handleDownloadError = useCallback(() => {
    setDownloadingModelName(null);
    setDownloadingDisplayName(null);
    pendingRunRef.current = null;
  }, []);

  useModelDownloadToast({
    modelName: downloadingModelName || '',
    displayName: downloadingDisplayName || '',
    enabled: !!downloadingModelName,
    onComplete: handleDownloadComplete,
    onError: handleDownloadError,
  });

  async function handleSubmit(
    data: GenerationFormValues,
    selectedProfileId: string | null,
  ): Promise<void> {
    if (!selectedProfileId) {
      toast({
        title: t('generation.profile.noneTitle'),
        description: t('generation.profile.noneDescription'),
        variant: 'destructive',
      });
      return;
    }

    // The selected id can point at a voice this database no longer knows --
    // deleted in another window, or replaced by a reinstall. Catching it here
    // turns a bare "Profile not found" into something the user can act on.
    if (profiles && !profiles.some((profile) => profile.id === selectedProfileId)) {
      toast({
        title: t('generation.profile.missingTitle'),
        description: t('generation.profile.missingDescription'),
        variant: 'destructive',
      });
      return;
    }

    const engine = data.engine || 'qwen';
    const { modelName, displayName } = resolveModelForEngine(engine, data.modelSize);

    // The app never fetches a model behind the reader's back.  When the
    // model that would read the text is not on the disk, the reader is asked
    // what to do: use one that is on the disk, or fetch this one first.
    try {
      const modelStatus = await apiClient.getModelStatus();
      const model = modelStatus.models.find((m) => m.model_name === modelName);

      if (model && !model.downloaded) {
        pendingRunRef.current = { data, profileId: selectedProfileId };
        setMissingModel({
          modelName,
          displayName,
          // The backend only reports a size for a model that is already on
          // the disk, so a model that is still missing has no size to quote.
          sizeMb: model.size_mb && model.size_mb > 0 ? model.size_mb : undefined,
          alternatives: localModelOptions(
            modelStatus.models,
            profiles?.find((profile) => profile.id === selectedProfileId),
          ),
        });
        return;
      }
    } catch (error) {
      console.error('Failed to check model status:', error);
    }

    await startGeneration(data, selectedProfileId);
  }

  /** Read the text with a model that is already on the disk. */
  function useLocalModel(value: string) {
    const pending = pendingRunRef.current;
    if (!pending) return;
    applyEngineSelection(form, value);
    pendingRunRef.current = null;
    setMissingModel(null);
    void startGeneration(form.getValues(), pending.profileId);
  }

  /** Fetch the model that is missing, then read the text. */
  async function downloadMissingModel() {
    const pending = pendingRunRef.current;
    if (!pending || !missingModel) return;
    setMissingModel(null);
    setDownloadingModelName(missingModel.modelName);
    setDownloadingDisplayName(missingModel.displayName);
    try {
      await apiClient.triggerModelDownload(missingModel.modelName);
    } catch (error) {
      setDownloadingModelName(null);
      setDownloadingDisplayName(null);
      toast({
        title: t('generation.modelMissing.downloadFailed'),
        description: error instanceof Error ? error.message : String(error),
        variant: 'destructive',
      });
    }
  }

  /** Leave the text alone; it stays in the box. */
  function cancelMissingModel() {
    pendingRunRef.current = null;
    setMissingModel(null);
  }

  return {
    form,
    handleSubmit,
    isPending: generation.isPending,
    // The mutation only starts after the model check round-trip, so the button
    // has to look at the form's own submitting state too: otherwise a second
    // click in that window starts a second identical generation.
    isSubmitting: form.formState.isSubmitting,
    missingModel,
    useLocalModel,
    downloadMissingModel,
    cancelMissingModel,
  };
}
