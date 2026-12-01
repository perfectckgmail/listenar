import { Languages, Loader2, RotateCcw } from 'lucide-react';
import { useCallback, useEffect, useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { TranslationDownloadDialog } from '@/components/Translation/TranslationDownloadDialog';
import { TranslationModelSelect } from '@/components/Translation/TranslationModelSelect';
import { Badge } from '@/components/ui/badge';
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
import type { DocumentSession } from '@/lib/api/types';
import { ALL_LANGUAGES } from '@/lib/constants/languages';
import { useTranslationDownload } from '@/lib/hooks/useTranslationDownload';
import { useTranslationModels } from '@/lib/hooks/useTranslationModels';

interface TranslationPanelProps {
  /** The document that is open; the panel does nothing without one. */
  session: DocumentSession | null;
  /** Called with the session after it was translated or untranslated. */
  onSessionChange: (session: DocumentSession) => void;
  /** Called with the language the document is read in, or null for the original. */
  onTargetChange: (language: string | null) => void;
  /** Called after the document's wording changed, so the audio is redone. */
  onInvalidate?: () => void;
}

const LANGUAGE_CODES = Object.keys(ALL_LANGUAGES) as (keyof typeof ALL_LANGUAGES)[];

/**
 * The translation controls of the document reader.
 *
 * The reader picks a language pair and a model; the document is translated
 * first and the voice then reads the translation.  A model that is not on
 * disk is never fetched silently -- the reader is asked first.
 */
export function TranslationPanel({
  session,
  onSessionChange,
  onTargetChange,
  onInvalidate,
}: TranslationPanelProps) {
  const { t } = useTranslation();
  const { toast } = useToast();

  const [enabled, setEnabled] = useState(false);
  const [sourceLanguage, setSourceLanguage] = useState('auto');
  const [targetLanguage, setTargetLanguage] = useState<string>('zh');
  const [modelName, setModelName] = useState('');
  const [isTranslating, setIsTranslating] = useState(false);

  const { models, isLoading } = useTranslationModels(
    enabled ? sourceLanguage : null,
    enabled ? targetLanguage : null,
  );
  const { pending, downloading, ensure, confirm, cancel } = useTranslationDownload();

  // The list only holds the models that can do the chosen pair; when the
  // chosen model drops out of it, the first one takes over.
  useEffect(() => {
    if (!models.length) return;
    if (!models.some((model) => model.model_name === modelName)) {
      setModelName(models[0].model_name);
    }
  }, [models, modelName]);

  const selectedModel = useMemo(
    () => models.find((model) => model.model_name === modelName) ?? null,
    [models, modelName],
  );

  const appliedTranslation = session?.translation ?? null;
  const isTranslated =
    !!appliedTranslation &&
    appliedTranslation.target_language === targetLanguage &&
    appliedTranslation.model_name === modelName;

  useEffect(() => {
    onTargetChange(enabled && isTranslated ? targetLanguage : null);
  }, [enabled, isTranslated, onTargetChange, targetLanguage]);

  const runTranslation = useCallback(async (): Promise<boolean> => {
    if (!session) return false;
    setIsTranslating(true);
    try {
      const translated = await apiClient.translateDocument({
        doc_id: session.doc_id,
        model_name: modelName,
        source_language: sourceLanguage === 'auto' ? null : sourceLanguage,
        target_language: targetLanguage,
      });
      onSessionChange(translated);
      onInvalidate?.();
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
  }, [
    modelName,
    onInvalidate,
    onSessionChange,
    session,
    sourceLanguage,
    t,
    targetLanguage,
    toast,
  ]);

  const clearTranslation = useCallback(async () => {
    if (!session) return;
    setIsTranslating(true);
    try {
      const cleared = await apiClient.clearDocumentTranslation(session.doc_id);
      onSessionChange(cleared);
      onInvalidate?.();
    } catch (error) {
      toast({
        title: t('translation.errorTitle'),
        description: error instanceof Error ? error.message : String(error),
        variant: 'destructive',
      });
    } finally {
      setIsTranslating(false);
    }
  }, [onInvalidate, onSessionChange, session, t, toast]);

  if (!session) return null;

  return (
    <div className="flex flex-wrap items-center gap-2">
      <Button
        type="button"
        size="sm"
        variant={enabled ? 'default' : 'secondary'}
        onClick={() => setEnabled((value) => !value)}
        aria-pressed={enabled}
      >
        <Languages className="mr-1.5 h-4 w-4" />
        {t('translation.toggle')}
      </Button>

      {enabled && (
        <>
          <Select value={sourceLanguage} onValueChange={setSourceLanguage}>
            <SelectTrigger className="w-[132px]" aria-label={t('translation.source')}>
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="auto">{t('translation.autoDetect')}</SelectItem>
              {LANGUAGE_CODES.map((code) => (
                <SelectItem key={code} value={code}>
                  {ALL_LANGUAGES[code]}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>

          <span className="text-xs text-muted-foreground">→</span>

          <Select value={targetLanguage} onValueChange={setTargetLanguage}>
            <SelectTrigger className="w-[132px]" aria-label={t('translation.target')}>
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
            onChange={setModelName}
            disabled={isLoading}
            className="w-[220px]"
          />

          <Button
            type="button"
            size="sm"
            variant="secondary"
            disabled={!selectedModel || isTranslating}
            onClick={() => ensure(selectedModel, runTranslation)}
          >
            {isTranslating && <Loader2 className="mr-1.5 h-3.5 w-3.5 animate-spin" />}
            {isTranslated ? t('translation.retranslate') : t('translation.apply')}
          </Button>

          {appliedTranslation && (
            <Button
              type="button"
              size="sm"
              variant="ghost"
              onClick={clearTranslation}
              disabled={isTranslating}
            >
              <RotateCcw className="mr-1.5 h-3.5 w-3.5" />
              {t('translation.clear')}
            </Button>
          )}

          {appliedTranslation && (
            <Badge variant="secondary" className="text-xs">
              {t('translation.appliedTo', {
                language: ALL_LANGUAGES[
                  appliedTranslation.target_language as keyof typeof ALL_LANGUAGES
                ] ?? appliedTranslation.target_language,
              })}
            </Badge>
          )}
        </>
      )}

      <TranslationDownloadDialog
        model={pending?.model ?? null}
        downloading={!!downloading}
        onConfirm={() => void confirm()}
        onCancel={cancel}
      />
    </div>
  );
}
