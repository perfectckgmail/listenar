import { useTranslation } from 'react-i18next';

import { Progress } from '@/components/ui/progress';
import { useGenerationStore } from '@/stores/generationStore';

interface GenerationProgressLabelProps {
  generationId: string;
  status: string;
}

/**
 * Shows how far a running generation has come.
 *
 * The status stream pushes the percentage of the text that has already
 * been synthesized, so a long read shows real progress instead of an
 * endless spinner.
 */
export function GenerationProgressLabel({ generationId, status }: GenerationProgressLabelProps) {
  const { t } = useTranslation();
  const progress = useGenerationStore((s) => s.progress.get(generationId));

  if (status === 'loading_model') {
    return <span className="text-accent">{t('history.progress.loadingModel')}</span>;
  }

  if (!progress) {
    return <span className="text-accent">{t('history.progress.generating')}</span>;
  }

  const stageLabel =
    progress.stage === 'loading_model'
      ? t('history.progress.loadingModel')
      : progress.stage === 'finalizing'
        ? t('history.progress.finalizing')
        : t('history.progress.generating');

  return (
    <div className="flex flex-col gap-1">
      <span>
        <span className="text-accent">
          {stageLabel} {t('history.progress.percent', { percent: progress.percent })}
        </span>
        {progress.chunkTotal > 1 && (
          <span className="text-muted-foreground">
            {' · '}
            {t('history.progress.chunk', {
              index: progress.chunkIndex,
              total: progress.chunkTotal,
            })}
          </span>
        )}
      </span>
      <Progress value={progress.percent} className="h-[3px] w-full rounded-none" />
    </div>
  );
}
