import { CircleCheck, Download, Loader2 } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { Badge } from '@/components/ui/badge';
import type { ModelStatus } from '@/lib/api/types';
import { cn } from '@/lib/utils/cn';

interface ModelStatusBadgeProps {
  /** The cache state of one model; omit it to render the "not downloaded" state. */
  model?: ModelStatus;
  /** Hide the wording and show the icon only -- used in tight rows. */
  iconOnly?: boolean;
  className?: string;
}

/**
 * Marks a model as already on disk, still missing, or mid-download.
 *
 * The engine picker shows this next to every option so the user can tell
 * "ready to use right now" from "will pull ~2.4 GB on first use" before
 * they pick a voice, instead of finding out when the first sentence is
 * synthesized.
 */
export function ModelStatusBadge({ model, iconOnly, className }: ModelStatusBadgeProps) {
  const { t } = useTranslation();

  if (model?.downloading) {
    return (
      <Badge
        variant="outline"
        className={cn('h-5 gap-1 border-accent/40 text-accent text-[10px]', className)}
        title={t('models.status.downloading')}
      >
        <Loader2 className="h-3 w-3 animate-spin" />
        {!iconOnly && t('models.status.downloading')}
      </Badge>
    );
  }

  if (model?.downloaded) {
    return (
      <Badge
        variant="outline"
        className={cn(
          'h-5 gap-1 border-emerald-500/40 text-emerald-600 dark:text-emerald-400 text-[10px]',
          className,
        )}
        title={t('models.status.downloaded')}
      >
        <CircleCheck className="h-3 w-3" />
        {!iconOnly && t('models.status.downloaded')}
      </Badge>
    );
  }

  return (
    <Badge
      variant="outline"
      className={cn('h-5 gap-1 text-muted-foreground text-[10px]', className)}
      title={t('models.status.notDownloaded')}
    >
      <Download className="h-3 w-3" />
      {!iconOnly && t('models.status.notDownloaded')}
    </Badge>
  );
}
