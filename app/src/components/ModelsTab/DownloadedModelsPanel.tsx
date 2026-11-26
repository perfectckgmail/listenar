import { HardDrive } from 'lucide-react';
import { useMemo } from 'react';
import { useTranslation } from 'react-i18next';
import { Badge } from '@/components/ui/badge';
import type { ModelStatus } from '@/lib/api/types';
import { formatModelSize } from '@/lib/utils/modelSize';
import { DeleteModelButton } from './DeleteModelButton';

interface DownloadedModelsPanelProps {
  models: ModelStatus[];
}

/**
 * What the downloaded models cost on disk, with a way to give that space back.
 *
 * The model list below spreads every model across sections and only offers
 * a delete button inside the detail dialog, so the total was never visible.
 * This panel answers both questions at a glance: how much space is used,
 * and which model to remove first.
 */
export function DownloadedModelsPanel({ models }: DownloadedModelsPanelProps) {
  const { t } = useTranslation();

  const downloaded = useMemo(() => models.filter((model) => model.downloaded), [models]);
  const totalMb = useMemo(
    () => downloaded.reduce((sum, model) => sum + (model.size_mb ?? 0), 0),
    [downloaded],
  );

  if (downloaded.length === 0) {
    return null;
  }

  return (
    <div className="border rounded-lg overflow-hidden">
      <div className="flex items-center gap-2 px-3 py-2 bg-muted/50 text-xs font-medium text-muted-foreground">
        <HardDrive className="h-3.5 w-3.5" />
        <span>{t('models.downloaded.title')}</span>
        <div className="flex-1" />
        <Badge variant="outline" className="h-5 text-[10px] tabular-nums">
          {t('models.downloaded.total', { size: formatModelSize(totalMb) })}
        </Badge>
      </div>

      <div className="divide-y">
        {downloaded.map((model) => (
          <div key={model.model_name} className="flex items-center gap-3 px-3 py-1.5">
            <span className="text-sm flex-1 min-w-0 truncate">{model.display_name}</span>
            {model.loaded && (
              <Badge className="h-5 text-[10px] bg-accent/15 text-accent border-accent/30 hover:bg-accent/15">
                {t('models.status.loaded')}
              </Badge>
            )}
            <span className="text-xs text-muted-foreground tabular-nums w-20 text-right">
              {formatModelSize(model.size_mb)}
            </span>
            <DeleteModelButton
              model={model}
              variant="icon"
              disabled={model.loaded}
              disabledTitle={t('models.actions.unloadFirst')}
            />
          </div>
        ))}
      </div>

      <div className="px-3 py-2 text-[11px] text-muted-foreground border-t bg-muted/20">
        {t('models.downloaded.hint')}
      </div>
    </div>
  );
}
