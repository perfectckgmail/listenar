import { Loader2 } from 'lucide-react';
import { useCallback, useEffect, useMemo, useState } from 'react';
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
import { ALL_LANGUAGES } from '@/lib/constants/languages';
import { useTranslationDownload } from '@/lib/hooks/useTranslationDownload';
import { useTranslationModels } from '@/lib/hooks/useTranslationModels';

const LANGUAGE_CODES = Object.keys(ALL_LANGUAGES) as (keyof typeof ALL_LANGUAGES)[];

interface TranslateInputControlProps {
  /** The text that would be translated. */
  text: string;
  /** Called with the translation and the language it is in. */
  onTranslate: (translated: string, targetLanguage: string) => void;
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
 * The component keeps its state while it is out of sight, so the language
 * pair and the model that were chosen are still there the next time it is
 * opened.
 */
export function TranslateInputControl({
  text,
  onTranslate,
  onRestore,
  translatedTo,
  open,
  disabled = false,
}: TranslateInputControlProps) {
  const { t } = useTranslation();
  const { toast } = useToast();

  const [sourceLanguage, setSourceLanguage] = useState('auto');
  const [targetLanguage, setTargetLanguage] = useState<string>('zh');
  const [modelName, setModelName] = useState('');
  const [isTranslating, setIsTranslating] = useState(false);

  const { models, isLoading } = useTranslationModels(
    open ? sourceLanguage : null,
    open ? targetLanguage : null,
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

  const runTranslation = useCallback(async () => {
    if (!text.trim()) return;
    setIsTranslating(true);
    try {
      const result = await apiClient.translateText({
        text,
        model_name: modelName,
        source_language: sourceLanguage === 'auto' ? null : sourceLanguage,
        target_language: targetLanguage,
      });
      onTranslate(result.translation, targetLanguage);
      toast({ title: t('translation.done') });
    } catch (error) {
      toast({
        title: t('translation.errorTitle'),
        description: error instanceof Error ? error.message : String(error),
        variant: 'destructive',
      });
    } finally {
      setIsTranslating(false);
    }
  }, [modelName, onTranslate, sourceLanguage, t, targetLanguage, text, toast]);

  if (!open) return null;

  return (
    <div className="flex flex-wrap items-center gap-2">
      <Select value={sourceLanguage} onValueChange={setSourceLanguage}>
        <SelectTrigger className="h-8 w-[120px] text-xs" aria-label={t('translation.source')}>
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
        onChange={setModelName}
        disabled={isLoading}
        className="h-8 w-[200px] text-xs"
      />

      <Button
        type="button"
        size="sm"
        variant="secondary"
        className="h-8"
        disabled={!selectedModel || isTranslating || disabled || !text.trim()}
        onClick={() => ensure(selectedModel, runTranslation)}
      >
        {isTranslating && <Loader2 className="mr-1.5 h-3.5 w-3.5 animate-spin" />}
        {t('translation.apply')}
      </Button>

      {translatedTo && (
        <TranslationStatus language={translatedTo} onRestore={onRestore} />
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
