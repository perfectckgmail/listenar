import { useMutation, useQuery } from '@tanstack/react-query';
import { useMatchRoute } from '@tanstack/react-router';
import { AnimatePresence, motion } from 'framer-motion';
import { Dices, Languages, Loader2, SlidersHorizontal, Sparkles, Wand2 } from 'lucide-react';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { ModelMissingDialog } from '@/components/Generation/ModelMissingDialog';
import {
  TranslateInputControl,
  type TranslateControlHandle,
} from '@/components/Translation/TranslateInputControl';
import { TranslationStatus } from '@/components/Translation/TranslationStatus';
import { Button } from '@/components/ui/button';
import { Form, FormControl, FormField, FormItem, FormMessage } from '@/components/ui/form';
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select';
import { Textarea } from '@/components/ui/textarea';
import { useToast } from '@/components/ui/use-toast';
import { apiClient } from '@/lib/api/client';
import { engineSupportsInstruct, getAvailableOptions, isFormModelSize } from '@/lib/constants/engines';
import {
  ALL_LANGUAGES,
  AUTO_LANGUAGE,
  ENGINE_LANGUAGES,
  engineSupportsAutoLanguage,
  getLanguageOptionsForEngine,
  type LanguageCode,
} from '@/lib/constants/languages';
import { useGenerationForm, type GenerationFormValues } from '@/lib/hooks/useGenerationForm';
import { useModelStatusMap } from '@/lib/hooks/useModelStatus';
import { useProfile, useProfiles } from '@/lib/hooks/useProfiles';
import { useStory } from '@/lib/hooks/useStories';
import { cn } from '@/lib/utils/cn';
import { useGenerationDraftStore } from '@/stores/generationDraftStore';
import { useGenerationStore } from '@/stores/generationStore';
import { usePlayerStore } from '@/stores/playerStore';
import { usePreferencesStore } from '@/stores/preferencesStore';
import { useStoryStore } from '@/stores/storyStore';
import { useUIStore } from '@/stores/uiStore';
import { EngineModelSelector } from './EngineModelSelector';
import { ParalinguisticInput } from './ParalinguisticInput';

interface FloatingGenerateBoxProps {
  isPlayerOpen?: boolean;
  showVoiceSelector?: boolean;
}

export function FloatingGenerateBox({
  isPlayerOpen = false,
  showVoiceSelector = false,
}: FloatingGenerateBoxProps) {
  const { t } = useTranslation();
  const selectedProfileId = useUIStore((state) => state.selectedProfileId);
  const setSelectedProfileId = useUIStore((state) => state.setSelectedProfileId);
  const setSelectedEngine = useUIStore((state) => state.setSelectedEngine);
  // The choices made last time: the model, the language, the effect and the
  // translation pair.  They are picked once and then used again.
  const preferences = usePreferencesStore((s) => s.preferences);
  const setPreferences = usePreferencesStore((s) => s.setPreferences);
  const { data: selectedProfile } = useProfile(selectedProfileId || '');
  const { data: profiles } = useProfiles();
  const [isExpanded, setIsExpanded] = useState(false);
  const [isInstructExpanded, setIsInstructExpanded] = useState(false);
  const [isTranslationOpen, setIsTranslationOpen] = useState(false);
  const [translatedLanguage, setTranslatedLanguage] = useState<string | null>(null);
  // The effect that was used last time.
  const [selectedPresetId, setSelectedPresetId] = useState<string | null>(
    preferences.effectPresetId,
  );
  const containerRef = useRef<HTMLDivElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);
  // The translation the reader asked for, so the text can be translated
  // before it is read out loud.
  const translateRef = useRef<TranslateControlHandle>(null);
  // The wording before the translation, so it can be put back.
  const originalTextRef = useRef<string | null>(null);
  // The language the text was written in before it was translated, so the
  // history can mark the reading as a translation.
  const translatedFromRef = useRef<string | null>(null);
  // The language the voice was last switched to, so the reader is told once.
  const announcedLanguageRef = useRef<string | null>(null);
  const matchRoute = useMatchRoute();
  const isStoriesRoute = matchRoute({ to: '/stories' });
  const selectedStoryId = useStoryStore((state) => state.selectedStoryId);
  const trackEditorHeight = useStoryStore((state) => state.trackEditorHeight);
  const { data: currentStory } = useStory(selectedStoryId);
  const addPendingStoryAdd = useGenerationStore((s) => s.addPendingStoryAdd);
  const setDraft = useGenerationDraftStore((s) => s.setDraft);
  const { toast } = useToast();
  const playerHeight = usePlayerStore((state) => state.playerHeight);

  const composeMutation = useMutation({
    mutationFn: async () => {
      if (!selectedProfileId) throw new Error('No profile selected');
      return apiClient.composeWithPersonality(selectedProfileId);
    },
    onError: (err: Error) => {
      toast({
        title: t('generation.compose.failedTitle'),
        description: err.message || t('generation.compose.failedDescription'),
        variant: 'destructive',
      });
    },
  });

  // Fetch effect presets for the dropdown
  const { data: effectPresets } = useQuery({
    queryKey: ['effectPresets'],
    queryFn: () => apiClient.listEffectPresets(),
  });

  // Calculate if track editor is visible (on stories route with items)
  const hasTrackEditor = isStoriesRoute && currentStory && currentStory.items.length > 0;

  const {
    form,
    handleSubmit,
    isPending,
    isSubmitting,
    missingModel,
    useLocalModel,
    downloadMissingModel,
    cancelMissingModel,
  } = useGenerationForm({
    // The model, the language and the effect are the ones that were used
    // last time, so the reader does not pick them again every day.
    defaultValues: {
      engine: preferences.engine as GenerationFormValues['engine'],
      modelSize: preferences.modelSize as GenerationFormValues['modelSize'],
      language: preferences.language as GenerationFormValues['language'],
      personality: preferences.personality,
      instruct: preferences.instruct,
    },
    onSuccess: async (generationId) => {
      setIsExpanded(false);
      // The box is empty again, so the translation is over: the language goes
      // back to "let the engine work it out" and the voice filter with it.
      form.setValue('language', AUTO_LANGUAGE);
      originalTextRef.current = null;
      translatedFromRef.current = null;
      announcedLanguageRef.current = null;
      setTranslatedLanguage(null);
      // The translation is over, so the draft keeps no trace of it either.
      setDraft({ translatedLanguage: null, originalText: null, translatedFrom: null });
      // Defer the story add until TTS completes -- useGenerationProgress handles it
      if (isStoriesRoute && selectedStoryId && generationId) {
        addPendingStoryAdd(generationId, selectedStoryId);
      }
    },
    getEffectsChain: () => {
      if (!selectedPresetId) return undefined;
      // Profile's own effects chain (no matching preset)
      if (selectedPresetId === '_profile') {
        return selectedProfile?.effects_chain ?? undefined;
      }
      if (!effectPresets) return undefined;
      const preset = effectPresets.find((p) => p.id === selectedPresetId);
      return preset?.effects_chain;
    },
    getTranslationOrigin: () => translatedFromRef.current ?? undefined,
    // The wording before the translation travels with the generation, so the
    // history can show the reader the original next to the translation.
    getOriginalText: () => originalTextRef.current ?? undefined,
  });

  // The box is built again every time the reader walks to another part of
  // the app and comes back, so the wording is taken out of the store when it
  // opens again.
  const restoredDraftRef = useRef(false);
  const draftProfileRef = useRef<string | null | undefined>(undefined);
  useEffect(() => {
    if (restoredDraftRef.current) return;
    restoredDraftRef.current = true;
    // The voice the wording was written for keeps its say over the engine
    // and the language that come with it -- and so do the choices that were
    // remembered from last time.
    draftProfileRef.current = useUIStore.getState().selectedProfileId;
    const stored = useGenerationDraftStore.getState().draft;
    if (!stored.text && !stored.translatedLanguage) return;
    const current = form.getValues();
    form.reset({
      ...current,
      text: stored.text,
      language: (stored.language || AUTO_LANGUAGE) as GenerationFormValues['language'],
    });
    originalTextRef.current = stored.originalText;
    translatedFromRef.current = stored.translatedFrom;
    setTranslatedLanguage(stored.translatedLanguage);
    setIsExpanded(true);
  }, [form]);

  // The wording is kept in the store, so it survives a walk through the app.
  const watchedText = form.watch('text');
  const watchedLanguage = form.watch('language');
  const watchedEngine = form.watch('engine');
  const didWriteDraftRef = useRef(false);
  useEffect(() => {
    // The first run belongs to the restore above, which has already put the
    // wording where it belongs.
    if (!didWriteDraftRef.current) {
      didWriteDraftRef.current = true;
      return;
    }
    setDraft({
      text: watchedText ?? '',
      language: watchedLanguage ?? AUTO_LANGUAGE,
    });
  }, [setDraft, watchedLanguage, watchedText]);

  // Click away handler to collapse the box
  useEffect(() => {
    function handleClickOutside(event: MouseEvent) {
      const target = event.target as HTMLElement;

      // Don't collapse if clicking inside the container
      if (containerRef.current?.contains(target)) {
        return;
      }

      // Don't collapse if clicking on a Select dropdown (which renders in a portal)
      if (
        target.closest('[role="listbox"]') ||
        target.closest('[data-radix-popper-content-wrapper]')
      ) {
        return;
      }

      setIsExpanded(false);
    }

    if (isExpanded) {
      document.addEventListener('mousedown', handleClickOutside);
    }

    return () => {
      document.removeEventListener('mousedown', handleClickOutside);
    };
  }, [isExpanded]);

  // Set first voice as default if none selected
  useEffect(() => {
    if (!selectedProfileId && profiles && profiles.length > 0) {
      setSelectedProfileId(profiles[0].id);
    }
  }, [selectedProfileId, profiles, setSelectedProfileId]);

  /**
   * The voices that can read the language the text is in.
   *
   * A translated text is read in the language it was translated into, so the
   * voice has to be able to speak it -- a Chinese Kokoro preset cannot read
   * English text out loud.
   */
  const readableProfiles = useMemo(() => {
    const all = profiles ?? [];
    if (!translatedLanguage) return all;
    const matching = all.filter((profile) =>
      (profile.speaks_languages ?? []).includes(translatedLanguage),
    );
    // Nothing matches: keep the full list rather than an empty picker.
    return matching.length > 0 ? matching : all;
  }, [profiles, translatedLanguage]);

  // The voice has to follow the translation: a voice that cannot speak the
  // language would read the translation out in the wrong one.
  useEffect(() => {
    if (!translatedLanguage) return;
    const current = profiles?.find((profile) => profile.id === selectedProfileId);
    if (!current) return;
    if ((current.speaks_languages ?? []).includes(translatedLanguage)) return;
    const next = readableProfiles[0];
    if (!next) return;
    setSelectedProfileId(next.id);
    if (announcedLanguageRef.current !== translatedLanguage) {
      announcedLanguageRef.current = translatedLanguage;
      toast({
        title: t('translation.voiceSwitched', { name: next.name }),
        description: t('translation.voiceSwitchedDescription', {
          language:
            ALL_LANGUAGES[translatedLanguage as keyof typeof ALL_LANGUAGES] ?? translatedLanguage,
        }),
      });
    }
  }, [
    profiles,
    readableProfiles,
    selectedProfileId,
    setSelectedProfileId,
    t,
    toast,
    translatedLanguage,
  ]);

  /** Put the translation into the box and read it in its language. */
  const handleTranslate = useCallback(
    (translated: string, targetLanguage: string, sourceLanguage: string) => {
      if (originalTextRef.current === null) {
        originalTextRef.current = form.getValues('text');
      }
      form.setValue('text', translated, { shouldDirty: true });
      form.setValue('language', targetLanguage as LanguageCode, { shouldDirty: true });
      translatedFromRef.current = sourceLanguage;
      setTranslatedLanguage(targetLanguage);
      setDraft({
        translatedLanguage: targetLanguage,
        originalText: originalTextRef.current,
        translatedFrom: sourceLanguage,
      });
      setIsExpanded(true);
    },
    [form, setDraft],
  );

  /** Put the original wording back. */
  const handleRestore = useCallback(() => {
    if (originalTextRef.current === null) return;
    form.setValue('text', originalTextRef.current, { shouldDirty: true });
    form.setValue('language', AUTO_LANGUAGE, { shouldDirty: true });
    originalTextRef.current = null;
    translatedFromRef.current = null;
    announcedLanguageRef.current = null;
    setTranslatedLanguage(null);
    setDraft({ translatedLanguage: null, originalText: null, translatedFrom: null });
  }, [form, setDraft]);

  // Sync engine selection to global store so ProfileList can filter
  useEffect(() => {
    if (watchedEngine) {
      setSelectedEngine(watchedEngine);
    }
  }, [watchedEngine, setSelectedEngine]);

  // Sync generation form language, engine, and effects with selected profile
  type EngineValue =
    | 'qwen'
    | 'luxtts'
    | 'chatterbox'
    | 'chatterbox_turbo'
    | 'tada'
    | 'kokoro'
    | 'qwen_custom_voice'
    | 'qwen_voice_design'
    | 'omnivoice';
  useEffect(() => {
    // A wording that was kept from before keeps the engine and the language
    // it was written with -- as long as the same voice is picked, because
    // another voice may well want another engine.
    const profileId = selectedProfile?.id ?? null;
    const draftKeepsChoice =
      draftProfileRef.current !== undefined && draftProfileRef.current === profileId;

    if (!draftKeepsChoice) {
      // An explicit "Auto-detect" wins over the profile's language -- that is
      // the whole point of the option.  A translated text is the exception: it
      // is read in the language it was translated into, whatever the voice's
      // own language is.
      if (
        !translatedLanguage &&
        selectedProfile?.language &&
        form.getValues('language') !== AUTO_LANGUAGE
      ) {
        form.setValue('language', selectedProfile.language as LanguageCode);
      }
      // Auto-switch engine to match the profile
      const engine = selectedProfile?.default_engine ?? selectedProfile?.preset_engine;
      if (engine) {
        form.setValue('engine', engine as EngineValue);
      } else if (
        selectedProfile &&
        selectedProfile.voice_type !== 'preset' &&
        selectedProfile.voice_type !== 'designed'
      ) {
        // Cloned profile with no default — ensure a compatible (non-preset) engine.
        // Designed profiles are excluded: they always carry a design engine and
        // would be broken by a fallback to qwen.
        const currentEngine = form.getValues('engine');
        const presetEngines = new Set(['kokoro', 'qwen_custom_voice', 'qwen_voice_design']);
        if (currentEngine && presetEngines.has(currentEngine)) {
          form.setValue('engine', 'qwen');
        }
      }
    }
    // The engine has to be able to read the language the text is in.  An
    // English-only engine cannot read a Chinese translation out loud.
    if (translatedLanguage) {
      const current = form.getValues('engine') || 'qwen';
      if (!ENGINE_LANGUAGES[current]?.includes(translatedLanguage as LanguageCode)) {
        const multilingual = (Object.keys(ENGINE_LANGUAGES) as string[]).find((name) =>
          ENGINE_LANGUAGES[name].includes(translatedLanguage as LanguageCode),
        );
        if (multilingual) {
          form.setValue('engine', multilingual as EngineValue);
        }
      }
    }
    // Pre-fill effects from profile defaults
    if (
      !draftKeepsChoice &&
      selectedProfile?.effects_chain &&
      selectedProfile.effects_chain.length > 0 &&
      effectPresets
    ) {
      // Try to match against a known preset
      const profileChainJson = JSON.stringify(selectedProfile.effects_chain);
      const matchingPreset = effectPresets.find(
        (p) => JSON.stringify(p.effects_chain) === profileChainJson,
      );
      if (matchingPreset) {
        setSelectedPresetId(matchingPreset.id);
        setPreferences({ effectPresetId: matchingPreset.id });
      } else {
        // No matching preset — use special value to pass profile chain directly
        setSelectedPresetId('_profile');
        setPreferences({ effectPresetId: '_profile' });
      }
    } else if (
      !draftKeepsChoice &&
      selectedProfile &&
      (!selectedProfile.effects_chain || selectedProfile.effects_chain.length === 0)
    ) {
      setSelectedPresetId(null);
      setPreferences({ effectPresetId: null });
    }
    // Persona toggle only applies when the profile has a personality prompt.
    if (selectedProfile && !selectedProfile.personality?.trim()) {
      form.setValue('personality', false);
    }
  }, [selectedProfile, effectPresets, form, setPreferences, translatedLanguage]);

  // The model that reads the text when the reader has not picked one: the
  // first one of the engine in play that is already on the disk.  A model
  // that still has to be fetched is no good as a default -- the reader would
  // have to wait for a download before hearing anything at all.  A model the
  // reader picked by hand is left alone, even when it is not on the disk:
  // then the reader is asked whether to fetch it.
  const modelStatus = useModelStatusMap();
  useEffect(() => {
    if (preferences.modelChosen) return;
    const engineInPlay =
      selectedProfile?.default_engine ??
      selectedProfile?.preset_engine ??
      watchedEngine ??
      preferences.engine;
    const options = getAvailableOptions(selectedProfile).filter(
      (option) => option.engine === engineInPlay,
    );
    const onDisk = options.find((option) => modelStatus.get(option.modelName)?.downloaded);
    if (!onDisk) return;
    // Engines that come in one size only carry their size in their name; the
    // form has no box for those, so the size it holds stays as it is.
    const size = isFormModelSize(onDisk.size) ? onDisk.size : undefined;
    if (!size) return;
    if (size !== preferences.modelSize) {
      setPreferences({ modelSize: size });
    }
    if (form.getValues('modelSize') !== size) {
      form.setValue('modelSize', size);
    }
  }, [form, modelStatus, preferences, selectedProfile, setPreferences, watchedEngine]);

  // Auto-resize textarea based on content (only when expanded)
  useEffect(() => {
    if (!isExpanded) {
      // Reset textarea height after collapse animation completes
      const timeoutId = setTimeout(() => {
        const textarea = textareaRef.current;
        if (textarea) {
          textarea.style.height = '32px';
          textarea.style.overflowY = 'hidden';
        }
      }, 200); // Wait for animation to complete
      return () => clearTimeout(timeoutId);
    }

    const textarea = textareaRef.current;
    if (!textarea) return;

    const adjustHeight = () => {
      textarea.style.height = 'auto';
      const scrollHeight = textarea.scrollHeight;
      const minHeight = 100; // Expanded minimum
      const maxHeight = 300; // Max height in pixels
      const targetHeight = Math.max(minHeight, Math.min(scrollHeight, maxHeight));
      textarea.style.height = `${targetHeight}px`;

      // Show scrollbar if content exceeds max height
      if (scrollHeight > maxHeight) {
        textarea.style.overflowY = 'auto';
      } else {
        textarea.style.overflowY = 'hidden';
      }
    };

    // Small delay to let framer animation complete
    const timeoutId = setTimeout(() => {
      adjustHeight();
    }, 200);

    // Adjust on mount and when value changes
    adjustHeight();

    // Watch for input changes
    textarea.addEventListener('input', adjustHeight);

    return () => {
      clearTimeout(timeoutId);
      textarea.removeEventListener('input', adjustHeight);
    };
  }, [isExpanded]);

  async function onSubmit(data: Parameters<typeof handleSubmit>[0]) {
    // The reader picked a target language, so the text is translated first and
    // the translation is what gets read out loud.  A translation that does
    // not go through stops the reading, so the reader does not hear the
    // wrong language.
    const translation = translateRef.current;
    if (translation?.needsTranslation()) {
      const translated = await translation.translate();
      if (!translated) return;
      // The box now holds the translation and the language it is in.
      data = form.getValues();
    }
    await handleSubmit(data, selectedProfileId);
  }

  return (
    <motion.div
      ref={containerRef}
      className={cn(
        'fixed',
        isStoriesRoute
          ? // Aligned with StoryContent: sidebar + list width + gap (tab bleeds with -mx-8)
            'left-[calc(5rem+360px+1.5rem)] right-8'
          : 'left-[calc(5rem+2rem)] right-8 lg:right-auto lg:w-[calc((100%-5rem-4rem)/2-1rem)]',
      )}
      style={{
        // On stories route: offset by track editor height when visible
        // On other routes: offset by the player bar height when it is visible
        bottom: hasTrackEditor
          ? `${trackEditorHeight + 24}px`
          : isPlayerOpen
            ? `${playerHeight + 24}px`
            : '1.5rem',
      }}
    >
      <motion.div
        className="bg-background/30 backdrop-blur-2xl border border-accent/20 rounded-[2rem] shadow-2xl hover:bg-background/40 hover:border-accent/20 transition-all duration-300 p-3"
        transition={{ duration: 0.6, ease: 'easeInOut' }}
      >
        <Form {...form}>
          <form onSubmit={form.handleSubmit(onSubmit)}>
            <div className="flex gap-2">
              <motion.div className="flex-1" transition={{ duration: 0.3, ease: 'easeOut' }}>
                <FormField
                  control={form.control}
                  name="text"
                  render={({ field }) => (
                    <FormItem>
                      <FormControl>
                        <motion.div
                          animate={{
                            height: isExpanded ? 'auto' : '32px',
                          }}
                          transition={{ duration: 0.15, ease: 'easeOut' }}
                          style={{ overflow: 'hidden' }}
                        >
                          {form.watch('engine') === 'chatterbox_turbo' ? (
                            <ParalinguisticInput
                              value={field.value}
                              onChange={field.onChange}
                              placeholder={
                                isStoriesRoute && currentStory
                                  ? t('generation.placeholder.storyWithEffects', {
                                      name: currentStory.name,
                                    })
                                  : selectedProfile
                                    ? t('generation.placeholder.effectsHint')
                                    : t('generation.placeholder.selectVoice')
                              }
                              className="px-3 py-2 resize-none bg-transparent border-none focus-visible:ring-0 focus-visible:ring-offset-0 focus:outline-none focus:ring-0 outline-none ring-0 rounded-2xl text-sm w-full"
                              style={{
                                minHeight: isExpanded ? '100px' : '32px',
                                maxHeight: '300px',
                                overflowY: 'auto',
                              }}
                              disabled={!selectedProfileId}
                              onClick={() => setIsExpanded(true)}
                              onFocus={() => setIsExpanded(true)}
                            />
                          ) : (
                            <Textarea
                              {...field}
                              ref={(node: HTMLTextAreaElement | null) => {
                                textareaRef.current = node;
                                if (typeof field.ref === 'function') {
                                  field.ref(node);
                                }
                              }}
                              placeholder={
                                isStoriesRoute && currentStory
                                  ? t('generation.placeholder.story', { name: currentStory.name })
                                  : selectedProfile
                                    ? t('generation.placeholder.profile', {
                                        name: selectedProfile.name,
                                      })
                                    : t('generation.placeholder.selectVoice')
                              }
                              className="resize-none bg-transparent border-none focus-visible:ring-0 focus-visible:ring-offset-0 focus:outline-none focus:ring-0 outline-none ring-0 rounded-2xl text-sm placeholder:text-muted-foreground/60 w-full"
                              style={{
                                minHeight: isExpanded ? '100px' : '32px',
                                maxHeight: '300px',
                              }}
                              disabled={!selectedProfileId}
                              onClick={() => setIsExpanded(true)}
                              onFocus={() => setIsExpanded(true)}
                            />
                          )}
                        </motion.div>
                      </FormControl>
                      <FormMessage className="text-xs" />
                    </FormItem>
                  )}
                />
              </motion.div>

              <div className="flex items-start gap-2 shrink-0">
                {/* Compose — fills the textarea with a fresh in-character line. */}
                <AnimatePresence>
                  {selectedProfile?.personality?.trim() && (
                    <motion.div
                      initial={{ opacity: 0, scale: 0.8 }}
                      animate={{ opacity: 1, scale: 1 }}
                      exit={{ opacity: 0, scale: 0.8 }}
                      transition={{ duration: 0.2 }}
                    >
                      <div className="group relative">
                        <Button
                          type="button"
                          variant="ghost"
                          size="icon"
                          disabled={composeMutation.isPending || !selectedProfileId}
                          onClick={async () => {
                            // The mutation's own onError shows the toast; this
                            // catch keeps the rejection from escaping.
                            try {
                              const result = await composeMutation.mutateAsync();
                              form.setValue('text', result.text, { shouldDirty: true });
                              setIsExpanded(true);
                            } catch {
                              // already reported by the mutation
                            }
                          }}
                          className="h-10 w-10 rounded-full bg-card border border-border hover:bg-background/50 transition-all duration-200"
                          aria-label={t('generation.compose.ariaLabel')}
                        >
                          {composeMutation.isPending ? (
                            <Loader2 className="h-4 w-4 animate-spin" />
                          ) : (
                            <Dices className="h-4 w-4" />
                          )}
                        </Button>
                        <span className="pointer-events-none absolute bottom-full left-1/2 -translate-x-1/2 mb-2 whitespace-nowrap rounded-md bg-popover px-3 py-1.5 text-xs text-popover-foreground border border-border opacity-0 transition-opacity group-hover:opacity-100 z-[9999]">
                          {t('generation.compose.tooltip')}
                        </span>
                      </div>
                    </motion.div>
                  )}
                </AnimatePresence>

                {/* Persona — rewrite input through the profile's personality LLM before TTS. */}
                <AnimatePresence>
                  {selectedProfile?.personality?.trim() && (
                    <motion.div
                      initial={{ opacity: 0, scale: 0.8 }}
                      animate={{ opacity: 1, scale: 1 }}
                      exit={{ opacity: 0, scale: 0.8 }}
                      transition={{ duration: 0.2 }}
                    >
                      <FormField
                        control={form.control}
                        name="personality"
                        render={({ field }) => {
                          const active = !!field.value;
                          return (
                            <FormItem className="space-y-0">
                              <FormControl>
                                <div className="group relative">
                                  <Button
                                    type="button"
                                    variant="ghost"
                                    size="icon"
                                    onClick={() => {
                                      field.onChange(!active);
                                      // The setting that was used last time is
                                      // the one that is offered again.
                                      setPreferences({ personality: !active });
                                    }}
                                    className={cn(
                                      'h-10 w-10 rounded-full transition-all duration-200',
                                      active
                                        ? 'bg-accent text-accent-foreground border border-accent hover:bg-accent/90'
                                        : 'bg-card border border-border hover:bg-background/50',
                                    )}
                                    aria-label={
                                      active
                                        ? t('generation.persona.ariaLabelActive')
                                        : t('generation.persona.ariaLabelInactive')
                                    }
                                    aria-pressed={active}
                                  >
                                    <Wand2 className="h-4 w-4" />
                                  </Button>
                                  <span className="pointer-events-none absolute bottom-full left-1/2 -translate-x-1/2 mb-2 whitespace-nowrap rounded-md bg-popover px-3 py-1.5 text-xs text-popover-foreground border border-border opacity-0 transition-opacity group-hover:opacity-100 z-[9999]">
                                    {active
                                      ? t('generation.persona.tooltipActive')
                                      : t('generation.persona.tooltipInactive')}
                                  </span>
                                </div>
                              </FormControl>
                            </FormItem>
                          );
                        }}
                      />
                    </motion.div>
                  )}
                </AnimatePresence>

                {/* Instruct toggle — only for engines that honor the kwarg (see INSTRUCT_ENGINES) */}
                <AnimatePresence>
                  {isExpanded && engineSupportsInstruct(form.watch('engine')) && (
                    <motion.div
                      initial={{ opacity: 0, scale: 0.8 }}
                      animate={{ opacity: 1, scale: 1 }}
                      exit={{ opacity: 0, scale: 0.8 }}
                      transition={{ duration: 0.2 }}
                    >
                      <div className="group relative">
                        <Button
                          type="button"
                          variant="ghost"
                          size="icon"
                          onClick={() => setIsInstructExpanded((prev) => !prev)}
                          className={cn(
                            'h-10 w-10 rounded-full transition-all duration-200',
                            isInstructExpanded
                              ? 'bg-accent text-accent-foreground border border-accent hover:bg-accent/90'
                              : 'bg-card border border-border hover:bg-background/50',
                          )}
                          aria-label={
                            isInstructExpanded
                              ? t('generation.instruct.hide')
                              : t('generation.instruct.show')
                          }
                          aria-pressed={isInstructExpanded}
                        >
                          <SlidersHorizontal className="h-4 w-4" />
                        </Button>
                        <span className="pointer-events-none absolute bottom-full left-1/2 -translate-x-1/2 mb-2 whitespace-nowrap rounded-md bg-popover px-3 py-1.5 text-xs text-popover-foreground border border-border opacity-0 transition-opacity group-hover:opacity-100 z-[9999]">
                          {t('generation.instruct.tooltip')}
                        </span>
                      </div>
                    </motion.div>
                  )}
                </AnimatePresence>

                {/* Translate — the text is translated first, then read in that language. */}
                <div className="group relative">
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon"
                    onClick={() => setIsTranslationOpen((prev) => !prev)}
                    className={cn(
                      'h-10 w-10 rounded-full transition-all duration-200',
                      isTranslationOpen || translatedLanguage
                        ? 'bg-accent text-accent-foreground border border-accent hover:bg-accent/90'
                        : 'bg-card border border-border hover:bg-background/50',
                    )}
                    aria-label={t('translation.toggle')}
                    aria-pressed={isTranslationOpen}
                  >
                    <Languages className="h-4 w-4" />
                  </Button>
                  <span className="pointer-events-none absolute bottom-full left-1/2 -translate-x-1/2 mb-2 whitespace-nowrap rounded-md bg-popover px-3 py-1.5 text-xs text-popover-foreground border border-border opacity-0 transition-opacity group-hover:opacity-100 z-[9999]">
                    {t('translation.toggle')}
                  </span>
                </div>

                <div className="group relative">
                  <Button
                    type="submit"
                    disabled={isPending || isSubmitting || !selectedProfileId}
                    className="h-10 w-10 rounded-full bg-accent hover:bg-accent/90 hover:scale-105 text-accent-foreground shadow-lg hover:shadow-accent/50 transition-all duration-200"
                    size="icon"
                    aria-label={
                      isPending
                        ? t('generation.button.generating')
                        : !selectedProfileId
                          ? t('generation.button.selectFirst')
                          : t('generation.button.generate')
                    }
                  >
                    {isPending ? (
                      <Loader2 className="h-4 w-4 animate-spin" />
                    ) : (
                      <Sparkles className="h-4 w-4" />
                    )}
                  </Button>
                  <span className="pointer-events-none absolute bottom-full left-1/2 -translate-x-1/2 mb-2 whitespace-nowrap rounded-md bg-popover px-3 py-1.5 text-xs text-popover-foreground border border-border opacity-0 transition-opacity group-hover:opacity-100 z-[9999]">
                    {isPending
                      ? t('generation.button.generating')
                      : !selectedProfileId
                        ? t('generation.button.selectFirst')
                        : t('generation.button.generate')}
                  </span>
                </div>
              </div>
            </div>

            {/* The translation stays visible after the controls are put away. */}
            <AnimatePresence>
              {translatedLanguage && !isTranslationOpen && (
                <motion.div
                  initial={{ opacity: 0, height: 0 }}
                  animate={{ opacity: 1, height: 'auto' }}
                  exit={{ opacity: 0, height: 0 }}
                  transition={{ duration: 0.2, ease: 'easeOut' }}
                  className="overflow-hidden"
                >
                  <div className="mt-2">
                    <TranslationStatus language={translatedLanguage} onRestore={handleRestore} />
                  </div>
                </motion.div>
              )}
            </AnimatePresence>

            {/* Translation — the text is translated first, then read in that language. */}
            <motion.div
              initial={false}
              animate={{
                height: isTranslationOpen ? 'auto' : 0,
                opacity: isTranslationOpen ? 1 : 0,
              }}
              transition={{ duration: 0.2, ease: 'easeOut' }}
              className="overflow-hidden"
            >
              <div className="mt-2 rounded-2xl border border-accent/20 bg-card/60 p-2">
                <TranslateInputControl
                  ref={translateRef}
                  open={isTranslationOpen}
                  text={form.watch('text')}
                  disabled={!selectedProfileId}
                  translatedTo={translatedLanguage}
                  onTranslate={handleTranslate}
                  onRestore={handleRestore}
                />
              </div>
            </motion.div>

            {/* Additive instruct textarea — shown below main text when toggle is on and engine supports it */}
            <AnimatePresence>
              {isInstructExpanded && engineSupportsInstruct(form.watch('engine')) && (
                <motion.div
                  initial={{ opacity: 0, height: 0 }}
                  animate={{ opacity: 1, height: 'auto' }}
                  exit={{ opacity: 0, height: 0 }}
                  transition={{ duration: 0.2, ease: 'easeOut' }}
                  className="overflow-hidden"
                >
                  <FormField
                    control={form.control}
                    name="instruct"
                    render={({ field }) => (
                      <FormItem className="mt-2">
                        <FormControl>
                          <Textarea
                            {...field}
                            onChange={(event) => {
                              field.onChange(event);
                              // The direction that was written last time is the
                              // one that is there again.
                              setPreferences({ instruct: event.target.value });
                            }}
                            placeholder={
                              form.watch('engine') === 'omnivoice'
                                ? t('generation.instruct.placeholderOmnivoice')
                                : t('generation.instruct.placeholder')
                            }
                            className="resize-none bg-transparent border border-accent/20 focus-visible:ring-1 focus-visible:ring-accent/40 rounded-2xl text-sm placeholder:text-muted-foreground/60 w-full px-3 py-2"
                            style={{ minHeight: '60px', maxHeight: '160px' }}
                            maxLength={500}
                          />
                        </FormControl>
                        <FormMessage className="text-xs" />
                      </FormItem>
                    )}
                  />
                </motion.div>
              )}
            </AnimatePresence>

            <AnimatePresence>
              <motion.div
                initial={{ height: 0, opacity: 0 }}
                animate={{ height: 'auto', opacity: 1 }}
                exit={{ height: 0, opacity: 0 }}
                transition={{ duration: 0.3, ease: 'easeOut' }}
                className=" mt-3"
              >
                <div className="flex items-center gap-2">
                  {showVoiceSelector && (
                    <div className="flex-1">
                      <Select
                        value={selectedProfileId || ''}
                        onValueChange={(value) => setSelectedProfileId(value || null)}
                      >
                        <SelectTrigger className="h-8 text-xs bg-card border-border rounded-full hover:bg-background/50 transition-all w-full">
                          <SelectValue placeholder={t('generation.voiceSelector.placeholder')} />
                        </SelectTrigger>
                        <SelectContent side="top">
                          {readableProfiles?.map((profile) => (
                            <SelectItem key={profile.id} value={profile.id} className="text-xs">
                              {profile.name}
                            </SelectItem>
                          ))}
                        </SelectContent>
                      </Select>
                    </div>
                  )}

                  <FormField
                    control={form.control}
                    name="language"
                    render={({ field }) => {
                      const engineLangs = getLanguageOptionsForEngine(
                        form.watch('engine') || 'qwen',
                      );
                      const engine = form.watch('engine') || 'qwen';
                      const supportsAuto = engineSupportsAutoLanguage(engine);
                      return (
                        <FormItem className="flex-1 min-w-0 space-y-0">
                          <Select
                            onValueChange={(value) => {
                              field.onChange(value);
                              // The language that was used last time is the one
                              // that is offered again.
                              setPreferences({ language: value });
                            }}
                            value={field.value}
                          >
                            <FormControl>
                              <SelectTrigger className="h-8 text-xs bg-card border-border rounded-full hover:bg-background/50 transition-all">
                                <SelectValue />
                              </SelectTrigger>
                            </FormControl>
                            <SelectContent side="top">
                              {supportsAuto && (
                                <SelectItem value={AUTO_LANGUAGE} className="text-xs">
                                  {t('settings.captures.transcription.language.auto')}
                                </SelectItem>
                              )}
                              {engineLangs.map((lang) => (
                                <SelectItem key={lang.value} value={lang.value} className="text-xs">
                                  {lang.label}
                                </SelectItem>
                              ))}
                            </SelectContent>
                          </Select>
                          <FormMessage className="text-xs" />
                        </FormItem>
                      );
                    }}
                  />

                  <FormItem className="flex-[1.25] min-w-0 space-y-0">
                    <EngineModelSelector
                      form={form}
                      compact
                      onEngineChange={(value) => {
                        // The model that was used last time is the one that is
                        // offered again -- and a model the reader picked by
                        // hand is not swapped for another one later on.
                        const [engine, modelSize] = value.split(':');
                        setPreferences({
                          engine,
                          modelSize: modelSize ?? preferences.modelSize,
                          modelChosen: true,
                        });
                      }}
                    />
                  </FormItem>

                  <FormItem className="flex-1 min-w-0 space-y-0">
                    <Select
                      value={selectedPresetId || 'none'}
                      onValueChange={(value) => {
                        const preset = value === 'none' ? null : value;
                        setSelectedPresetId(preset);
                        // The effect that was used last time is the one that is
                        // offered again.
                        setPreferences({ effectPresetId: preset });
                      }}
                    >
                      <SelectTrigger className="h-8 text-xs bg-card border-border rounded-full hover:bg-background/50 transition-all">
                        <SelectValue placeholder={t('generation.effects.none')} />
                      </SelectTrigger>
                      <SelectContent side="top">
                        <SelectItem value="none" className="text-xs">
                          {t('generation.effects.none')}
                        </SelectItem>
                        {selectedProfile?.effects_chain &&
                          selectedProfile.effects_chain.length > 0 && (
                            <SelectItem value="_profile" className="text-xs">
                              {t('generation.effects.profileDefault')}
                            </SelectItem>
                          )}
                        {effectPresets?.map((preset) => (
                          <SelectItem key={preset.id} value={preset.id} className="text-xs">
                            {preset.name}
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                  </FormItem>
                </div>
              </motion.div>
            </AnimatePresence>
          </form>
        </Form>
      </motion.div>

      {/* The model that would read the text is not on the disk -- the reader
          decides what to do about it. */}
      <ModelMissingDialog
        key={missingModel?.modelName ?? 'none'}
        prompt={missingModel}
        onUseLocalModel={useLocalModel}
        onDownload={() => void downloadMissingModel()}
        onCancel={cancelMissingModel}
      />
    </motion.div>
  );
}
