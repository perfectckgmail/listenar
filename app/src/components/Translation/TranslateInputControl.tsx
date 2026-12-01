import { Loader2 } from 'lucide-react';
import { forwardRef, useCallback, useEffect, useImperativeHandle, useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { TranslationDownloadDialog } from '@/components/Translation/TranslationDownloadDialog';
import { TranslationModelSelect } from '@/components/Translation/TranslationModelSelect';
import { TranslationStatus } from '@/components/Translation/TranslationStatus';
import { Button } from '@/components/ui/button';
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select';
import { useToast } from '@/components/ui/use-toast';
import { apiClient } from '@/lib/api/client';
import { ALL_LANGUAGES, type LanguageCode } from '@/lib/constants/languages';
import { useTranslationDownload } from '@/lib/hooks/useTranslationDownload';
import { useTranslationModels } from '@/lib/hooks/useTranslationModels';
import { detectSourceLanguage } from '@/lib/utils/detectLanguage';
import { canTranslateModel, pickTranslationModel } from '@/lib/utils/pickTranslationModel';
import { useGenerationDraftStore } from '@/stores/generationDraftStore';
import { usePreferencesStore } from '@/stores/preferencesStore';

const LANGUAGE_CODES = Object.keys(ALL_LANGUAGES) as (keyof typeof ALL_LANGUAGES)[];

/** What the reader can ask the control to do. */
export interface TranslateControlHandle {
  /** Whether the text still has to be translated before it is read out loud. */
  needsTranslation: () => boolean;
  /** Translate the text; says whether the translation went through. */
  translate: () => Promise<boolean>;
}

interface TranslateInputControlProps {
  /** The text that would be translated. */
  text: string;
  /** Called with the translation, the language it is in and the language it came from. */
  onTranslate: (translated: string, targetLanguage: string, sourceLanguage: string) => void;
  /** Called when the reader asks for the original wording back. */
  onRestore?: () => void;
  /** The language the text is in right now, or null when it is the original. */
  translatedTo?: string | null;
  /** Whether the controls are on show. */
  open: boolean;
  /** Whether the control may be used. */
  disabled?: boolean;
}

/**
 * Translates the text that is about to be read out loud.
 *
 * The text is translated first and the voice then reads the translation, so
 * a paragraph written in one language can be heard in another.  A model that
 * is not on the disk is never fetched silently -- the reader is asked first.
 *
 * Both choices are made for the reader: the language of the text is worked
 * out from the text itself, and the model that suits the pair is picked --
 * one that is already on the disk first.  A choice the reader makes by hand
 * is left alone.
 *
 * The component keeps its state while it is out of sight, so the language
 * pair and the model that were chosen are still there the next time it is
 * opened.
 *
 * The reader does not have to press the translate button: once a target
 * language is chosen, reading the text out loud translates it first.  The
 * button is still there for a reader who wants to see the translation before
 * it is read.
 */
export const TranslateInputControl = forwardRef<
  TranslateControlHandle,
  TranslateInputControlProps
>(function TranslateInputControl(
  { text, onTranslate, onRestore, translatedTo, open, disabled = false },
  ref,
) {
  const { t } = useTranslation();
  const { toast } = useToast();

  const sourceLanguage = usePreferencesStore((s) => s.preferences.translationSourceLanguage);
  const targetLanguage = usePreferencesStore((s) => s.preferences.translationTargetLanguage);
  const modelName = usePreferencesStore((s) => s.preferences.translationModelName);
  const targetChosen = usePreferencesStore((s) => s.preferences.translationTargetChosen);
  const modelChosen = usePreferencesStore((s) => s.preferences.translationModelChosen);
  const targetPicked = useGenerationDraftStore((s) => s.draft.translationTargetPicked);
  const sourcePicked = useGenerationDraftStore((s) => s.draft.translationSourcePicked);
  const originalText = useGenerationDraftStore((s) => s.draft.originalText);
  const setPreferences = usePreferencesStore((s) => s.setPreferences);
  const setDraft = useGenerationDraftStore((s) => s.setDraft);
  const [isTranslating, setIsTranslating] = useState(false);

  // The wording that is translated.  While a translation is in place this is
  // the original wording, so the language it is in stays the one the reader
  // started with -- and translating again means starting over, not turning
  // the translation into another language.
  const sourceText = translatedTo ? (originalText ?? text) : text;
  // The language the text is written in, worked out from the text itself.
  const detected = useMemo(() => detectSourceLanguage(sourceText), [sourceText]);
  // The source language the translation really uses: the reader's own choice
  // when there is one, the worked-out language otherwise.
  const effectiveSource = sourceLanguage === 'auto' ? detected : sourceLanguage;

  // The reader has said what they want: the panel is on show, or a language
  // was picked by hand, or a translation is already in place.  Picking by hand
  // counts only for this sitting -- the language that was chosen last time is
  // remembered, but a text is not translated behind the reader's back.
  const armed = open || targetPicked || sourcePicked || !!translatedTo;

  const { models, isLoading } = useTranslationModels(
    armed ? effectiveSource : null,
    armed ? targetLanguage : null,
  );
  const { pending, downloading, ensure, confirm, cancel } = useTranslationDownload();

  const selectedModel = useMemo(
    () => models.find((model) => model.model_name === modelName) ?? null,
    [models, modelName],
  );

  // The model is picked for the reader: one that is already on the disk
  // comes first, then the small checkpoint built for exactly this pair.
  // A model the reader picked by hand is left alone as long as it still fits.
  useEffect(() => {
    if (!models.length) return;
    const current = models.find((model) => model.model_name === modelName);
    // The language of the text is worked out from the text, so it is unknown
    // while the box is empty.  A model the reader picked by hand is left alone
    // then as well: a model built for one pair may well fit the text that is
    // yet to be written, and a pick that is undone the moment the box goes
    // empty is a pick that was never remembered.
    const sourceUnknown = effectiveSource === null;
    const targetFits =
      !current || !current.target_language || current.target_language === targetLanguage;
    const currentStillFits =
      !!current &&
      (canTranslateModel(current, effectiveSource, targetLanguage) ||
        (sourceUnknown && targetFits));
    if (modelChosen && currentStillFits) return;
    const best = pickTranslationModel(models, effectiveSource, targetLanguage);
    if (best && best.model_name !== modelName) {
      setPreferences({ translationModelName: best.model_name });
    }
  }, [
    effectiveSource,
    modelChosen,
    modelName,
    models,
    setPreferences,
    targetLanguage,
  ]);

  // Translating a text into the language it is already written in would be
  // pointless, so the target moves to the other language -- until the reader
  // picks a target of their own, or a translation is already in place.
  useEffect(() => {
    if (targetChosen) return;
    if (translatedTo) return;
    if (sourcePicked) return;
    if (!detected || detected !== targetLanguage) return;
    setPreferences({ translationTargetLanguage: targetLanguage === 'zh' ? 'en' : 'zh' });
  }, [detected, setPreferences, sourcePicked, targetChosen, targetLanguage, translatedTo]);

  const handleSourceChange = useCallback(
    (value: string) => {
      setDraft({ translationSourcePicked: true });
      setPreferences({ translationSourceLanguage: value });
    },
    [setDraft, setPreferences],
  );

  const handleTargetChange = useCallback(
    (value: string) => {
      setDraft({ translationTargetPicked: true });
      setPreferences({ translationTargetLanguage: value, translationTargetChosen: true });
    },
    [setDraft, setPreferences],
  );

  const handleModelChange = useCallback(
    (value: string) => {
      setDraft({ translationModelPicked: true });
      setPreferences({ translationModelName: value, translationModelChosen: true });
    },
    [setDraft, setPreferences],
  );

  const runTranslation = useCallback(async (): Promise<boolean> => {
    if (!sourceText.trim()) return false;
    if (!targetLanguage) return false;
    // Translating a text into the language it is already in would change
    // nothing, so there is nothing to do.
    if (effectiveSource && effectiveSource === targetLanguage) return true;
    setIsTranslating(true);
    try {
      const result = await apiClient.translateText({
        text: sourceText,
        model_name: modelName,
        source_language: effectiveSource,
        target_language: targetLanguage,
      });
      onTranslate(result.translation, targetLanguage, effectiveSource ?? 'auto');
      toast({ title: t('translation.done') });
      return true;
    } catch (error) {
      toast({
        title: t('translation.errorTitle'),
        description: error instanceof Error ? error.message : String(error),
        variant: 'destructive',
      });
      return false;
    } finally {
      setIsTranslating(false);
    }
  }, [effectiveSource, modelName, onTranslate, sourceText, t, targetLanguage, toast]);

  /** Translate the text, fetching the model first when it is missing. */
  const translate = useCallback(async (): Promise<boolean> => {
    if (!selectedModel) {
      toast({
        title: t('translation.errorTitle'),
        description: t('translation.noModel'),
        variant: 'destructive',
      });
      return false;
    }
    return ensure(selectedModel, runTranslation);
  }, [ensure, runTranslation, selectedModel, t, toast]);

  /** Whether the text still has to be translated before it is read out loud. */
  const needsTranslation = useCallback(() => {
    if (!armed) return false;
    if (!sourceText.trim()) return false;
    if (!targetLanguage) return false;
    // A translation into the target language is already in place.
    if (translatedTo && translatedTo === targetLanguage) return false;
    // Translating a text into the language it is already in changes nothing.
    if (effectiveSource && effectiveSource === targetLanguage) return false;
    return true;
  }, [armed, effectiveSource, sourceText, targetLanguage, translatedTo]);

  useImperativeHandle(
    ref,
    () => ({
      needsTranslation,
      translate,
    }),
    [needsTranslation, translate],
  );

  if (!open) return null;

  return (
    <div className="flex flex-wrap items-center gap-2">
      <Select value={sourceLanguage} onValueChange={handleSourceChange}>
        <SelectTrigger className="h-8 w-[130px] text-xs" aria-label={t('translation.source')}>
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          <SelectItem value="auto">
            {detected
              ? t('translation.autoDetected', {
                  language: ALL_LANGUAGES[detected as LanguageCode] ?? detected,
                })
              : t('translation.autoDetect')}
          </SelectItem>
          {LANGUAGE_CODES.map((code) => (
            <SelectItem key={code} value={code}>
              {ALL_LANGUAGES[code]}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>

      <span className="text-xs text-muted-foreground">→</span>

      <Select value={targetLanguage} onValueChange={handleTargetChange}>
        <SelectTrigger className="h-8 w-[120px] text-xs" aria-label={t('translation.target')}>
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          {LANGUAGE_CODES.map((code) => (
            <SelectItem key={code} value={code}>
              {ALL_LANGUAGES[code]}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>

      <TranslationModelSelect
        models={models}
        value={modelName}
        onChange={handleModelChange}
        disabled={isLoading}
        className="h-8 w-[200px] text-xs"
      />

      <Button
        type="button"
        size="sm"
        variant="secondary"
        className="h-8"
        disabled={!selectedModel || isTranslating || disabled || !sourceText.trim()}
        onClick={() => void translate()}
      >
        {isTranslating && <Loader2 className="mr-1.5 h-3.5 w-3.5 animate-spin" />}
        {t('translation.apply')}
      </Button>

      {translatedTo && <TranslationStatus language={translatedTo} onRestore={onRestore} />}

      <TranslationDownloadDialog
        model={pending?.model ?? null}
        downloading={!!downloading}
        onConfirm={() => void confirm()}
        onCancel={cancel}
      />
    </div>
  );
});
