import { Languages, Loader2 } from 'lucide-react';
import { useEffect, useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { TranslationDownloadDialog } from '@/components/Translation/TranslationDownloadDialog';
import { TranslationModelSelect } from '@/components/Translation/TranslationModelSelect';
import { Button } from '@/components/ui/button';
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select';
import { useToast } from '@/components/ui/use-toast';
import type { TranslationModelInfo } from '@/lib/api/types';
import { ALL_LANGUAGES } from '@/lib/constants/languages';
import { useTranslationDownload } from '@/lib/hooks/useTranslationDownload';
import { useTranslationModels } from '@/lib/hooks/useTranslationModels';

const LANGUAGE_CODES = Object.keys(ALL_LANGUAGES) as (keyof typeof ALL_LANGUAGES)[];

interface TranslateTranscriptButtonProps {
  /** The language the text is written in; null lets the model work it out. */
  sourceLanguage?: string | null;
  /** The language it should be translated into. */
  targetLanguage: string;
  /** Pick another target language. */
  onTargetLanguageChange?: (language: string) => void;
  /** Do the translation. */
  onTranslate: (target: string, model: TranslationModelInfo) => Promise<void> | void;
  /** Whether there is anything to translate. */
  disabled?: boolean;
}

/**
 * Translates a piece of text with a model the reader picks.
 *
 * The model that can do the chosen pair is picked by default, and a model
 * that is not on disk is never fetched silently -- the reader is asked
 * first, and cancelling brings them back to what they were doing.
 */
export function TranslateTranscriptButton({
  sourceLanguage,
  targetLanguage,
  onTargetLanguageChange,
  onTranslate,
  disabled,
}: TranslateTranscriptButtonProps) {
  const { t } = useTranslation();
  const { toast } = useToast();
  const [modelName, setModelName] = useState('');
  const [isBusy, setIsBusy] = useState(false);

  const { models } = useTranslationModels(sourceLanguage ?? null, targetLanguage);
  const { pending, downloading, ensure, confirm, cancel } = useTranslationDownload();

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

  const run = async () => {
    if (!selectedModel) return false;
    setIsBusy(true);
    try {
      await onTranslate(targetLanguage, selectedModel);
      return true;
    } catch (error) {
      toast({
        title: t('translation.errorTitle'),
        description: error instanceof Error ? error.message : String(error),
        variant: 'destructive',
      });
      return false;
    } finally {
      setIsBusy(false);
    }
  };

  return (
    <div className="flex flex-wrap items-center gap-2">
      {onTargetLanguageChange && (
        <Select value={targetLanguage} onValueChange={onTargetLanguageChange}>
          <SelectTrigger className="w-[132px]" aria-label={t('translation.target')}>
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {LANGUAGE_CODES.map((code) => (
              <SelectItem key={code} value={code} className="text-xs">
                {ALL_LANGUAGES[code]}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      )}

      <TranslationModelSelect
        models={models}
        value={modelName}
        onChange={setModelName}
        className="w-[220px]"
      />

      <Button
        type="button"
        size="sm"
        variant="outline"
        disabled={disabled || isBusy || !selectedModel}
        onClick={() => ensure(selectedModel, run)}
      >
        {isBusy ? (
          <Loader2 className="mr-1.5 h-3.5 w-3.5 animate-spin" />
        ) : (
          <Languages className="mr-1.5 h-3.5 w-3.5" />
        )}
        {t('translation.capture.action')}
      </Button>

      <TranslationDownloadDialog
        model={pending?.model ?? null}
        downloading={!!downloading}
        onConfirm={() => void confirm()}
        onCancel={cancel}
      />
    </div>
  );
}
