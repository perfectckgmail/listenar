import { CircleCheck, Download, Loader2 } from 'lucide-react';
import { useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select';
import type { ModelStatus } from '@/lib/api/types';
import { ALL_LANGUAGES } from '@/lib/constants/languages';
import { useTranslationModels } from '@/lib/hooks/useTranslationModels';

const LANGUAGE_CODES = Object.keys(ALL_LANGUAGES) as (keyof typeof ALL_LANGUAGES)[];

interface TranslationModelsSectionProps {
  /** Every model the server knows about. */
  models: ModelStatus[];
  /** Start the download of a model. */
  onDownload: (modelName: string) => void;
  /** Open the detail card of a model. */
  onOpenDetail: (model: ModelStatus) => void;
  /** The models whose download is running right now. */
  downloadingNames: Set<string>;
}

/**
 * The translation models of the app.
 *
 * Two kinds live here.  The Qwen3 models translate any pair and are the very
 * same weights the transcript cleanup uses, so they are listed twice but
 * downloaded once.  The Marian models are small and fast, but each one knows
 * exactly one pair -- so they are picked through a language-pair selector
 * instead of a list of a hundred and eighty rows.
 */
export function TranslationModelsSection({
  models,
  onDownload,
  onOpenDetail,
  downloadingNames,
}: TranslationModelsSectionProps) {
  const { t } = useTranslation();
  const { pairs } = useTranslationModels();
  const [source, setSource] = useState('en');
  const [target, setTarget] = useState('zh');

  const multilingual = useMemo(
    () => models.filter((model) => model.model_name.startsWith('qwen3-')),
    [models],
  );

  const availableTargets = useMemo(() => {
    const set = new Set(pairs.filter((pair) => pair.source_language === source).map((p) => p.target_language));
    return LANGUAGE_CODES.filter((code) => set.has(code));
  }, [pairs, source]);

  const pair = useMemo(
    () => pairs.find((item) => item.source_language === source && item.target_language === target) ?? null,
    [pairs, source, target],
  );

  const pairModel = pair ? models.find((model) => model.model_name === pair.model_name) : undefined;

  const renderRow = (model: ModelStatus, note?: string) => {
    const isDownloading = downloadingNames.has(model.model_name);
    return (
      <button
        key={model.model_name}
        type="button"
        onClick={() => onOpenDetail(model)}
        className="group flex w-full items-center gap-3 px-3 py-2.5 text-left transition-colors hover:bg-muted/50"
      >
        <div className="shrink-0">
          {isDownloading ? (
            <Loader2 className="h-4 w-4 animate-spin text-muted-foreground" />
          ) : model.downloaded ? (
            <CircleCheck className="h-4 w-4 text-emerald-500" />
          ) : (
            <Download className="h-4 w-4 text-muted-foreground/50" />
          )}
        </div>

        <div className="min-w-0 flex-1">
          <span className="text-sm font-medium">{model.display_name}</span>
          {note && <span className="ml-2 text-xs text-muted-foreground">{note}</span>}
        </div>

        <div className="flex shrink-0 items-center gap-2">
          {note && <Badge variant="outline" className="h-5 text-xs">{t('translation.model.shared')}</Badge>}
          {model.downloaded && !isDownloading && (
            <span className="text-xs text-muted-foreground">
              {model.size_mb ? `${(model.size_mb / 1024).toFixed(2)} GB` : ''}
            </span>
          )}
          {!model.downloaded && !isDownloading && (
            <Button
              size="sm"
              variant="outline"
              className="h-7 text-xs"
              onClick={(event) => {
                event.stopPropagation();
                onDownload(model.model_name);
              }}
            >
              {t('models.actions.download')}
            </Button>
          )}
        </div>
      </button>
    );
  };

  return (
    <div>
      <h2 className="mb-1 px-1 text-xs font-medium uppercase tracking-wider text-muted-foreground">
        {t('models.sections.translation')}
      </h2>
      <p className="mb-2 px-1 text-xs text-muted-foreground">{t('translation.modelsHint')}</p>

      <div className="mb-4 overflow-hidden rounded-lg border">
        <div className="bg-muted/40 px-3 py-1.5 text-xs font-medium text-muted-foreground">
          {t('translation.multilingual')}
        </div>
        <div className="divide-y">{multilingual.map((model) => renderRow(model))}</div>
      </div>

      <div className="overflow-hidden rounded-lg border">
        <div className="flex flex-wrap items-center gap-2 bg-muted/40 px-3 py-1.5">
          <span className="text-xs font-medium text-muted-foreground">
            {t('translation.singlePair')}
          </span>
          <Select
            value={source}
            onValueChange={(value) => {
              setSource(value);
              if (!availableTargets.includes(target as keyof typeof ALL_LANGUAGES)) {
                setTarget(availableTargets[0] ?? target);
              }
            }}
          >
            <SelectTrigger className="h-7 w-[120px] text-xs">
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
          <span className="text-xs text-muted-foreground">→</span>
          <Select value={target} onValueChange={setTarget}>
            <SelectTrigger className="h-7 w-[120px] text-xs">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {availableTargets.map((code) => (
                <SelectItem key={code} value={code} className="text-xs">
                  {ALL_LANGUAGES[code]}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>

        {pairModel ? (
          <div className="divide-y">{renderRow(pairModel)}</div>
        ) : (
          <p className="px-3 py-2.5 text-xs text-muted-foreground">{t('translation.noPair')}</p>
        )}
      </div>
    </div>
  );
}
