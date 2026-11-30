import { useTranslation } from 'react-i18next';
import { ModelStatusBadge } from '@/components/ModelsTab/ModelStatusBadge';
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select';
import type { ModelStatus, TranslationModelInfo } from '@/lib/api/types';
import { ALL_LANGUAGES } from '@/lib/constants/languages';

/** Turn a translation model into the badge's shape. */
function asModelStatus(model: TranslationModelInfo): ModelStatus {
  return {
    model_name: model.model_name,
    display_name: model.display_name,
    hf_repo_id: model.hf_repo_id ?? undefined,
    downloaded: model.downloaded,
    downloading: model.loading,
    size_mb: model.size_mb,
    loaded: false,
  };
}

interface TranslationModelSelectProps {
  models: TranslationModelInfo[];
  value: string;
  onChange: (modelName: string) => void;
  disabled?: boolean;
  className?: string;
}

/**
 * The name a translation model is shown under.
 *
 * A single-pair model says which pair it does; the multilingual one says
 * that it does any pair.
 */
export function translationModelLabel(model: TranslationModelInfo): string {
  if (model.source_language && model.target_language) {
    const source = ALL_LANGUAGES[model.source_language as keyof typeof ALL_LANGUAGES];
    const target = ALL_LANGUAGES[model.target_language as keyof typeof ALL_LANGUAGES];
    return `Marian ${source ?? model.source_language} → ${target ?? model.target_language}`;
  }
  return model.display_name;
}

/**
 * Picks the model that does the translation.
 *
 * The list only holds the models that can do the chosen pair, and every
 * option says whether it is already on disk -- the reader can see what a
 * translation will cost before they start it.
 */
export function TranslationModelSelect({
  models,
  value,
  onChange,
  disabled,
  className,
}: TranslationModelSelectProps) {
  const { t } = useTranslation();
  const selected = models.find((model) => model.model_name === value);

  return (
    <Select value={value} onValueChange={onChange} disabled={disabled}>
      <SelectTrigger className={className}>
        <SelectValue>
          <span className="flex min-w-0 items-center gap-1.5">
            <span className="min-w-0 truncate">
              {selected ? translationModelLabel(selected) : t('translation.model.placeholder')}
            </span>
            {selected && !selected.source_language && (
              <span className="shrink-0 text-xs text-muted-foreground">
                {t('translation.model.anyPair')}
              </span>
            )}
            {selected && (
              <ModelStatusBadge
                model={asModelStatus(selected)}
                iconOnly
                className="h-4 shrink-0 px-0.5"
              />
            )}
          </span>
        </SelectValue>
      </SelectTrigger>
      <SelectContent>
        {models.map((model) => (
          <SelectItem
            key={model.model_name}
            value={model.model_name}
            className="text-xs text-muted-foreground"
            textValue={translationModelLabel(model)}
          >
            <span className="flex items-center gap-1.5">
              <span>{translationModelLabel(model)}</span>
              {model.shared_with && (
                <span className="rounded-sm bg-muted px-1 text-xs font-medium leading-4 text-muted-foreground">
                  {t('translation.model.shared')}
                </span>
              )}
              <ModelStatusBadge model={asModelStatus(model)} />
            </span>
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}
