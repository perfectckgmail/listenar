import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Download, Languages, Loader2, Trash2, X } from 'lucide-react';
import { useCallback } from 'react';
import { useTranslation } from 'react-i18next';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Progress } from '@/components/ui/progress';
import { useToast } from '@/components/ui/use-toast';
import { apiClient } from '@/lib/api/client';
import type { DocumentExportJob } from '@/lib/api/types';
import { cn } from '@/lib/utils/cn';
import { usePlatform } from '@/platform/PlatformContext';

const STATUS_VARIANT: Record<DocumentExportJob['status'], 'secondary' | 'default' | 'destructive' | 'outline'> = {
  pending: 'secondary',
  running: 'default',
  done: 'outline',
  failed: 'destructive',
  cancelled: 'secondary',
};

// The brand colour is a light gold, so white text on it stays unreadable in
// the light theme. The running badge therefore uses a tinted gold background
// with the normal ink colour, which reads well in both themes.
const STATUS_CLASS: Partial<Record<DocumentExportJob['status'], string>> = {
  running: 'border-accent/50 bg-accent/20 text-foreground hover:bg-accent/30',
};

function formatBytes(bytes: number | null | undefined): string {
  if (!bytes || bytes <= 0) return '';
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

function formatClock(milliseconds: number | null | undefined): string {
  if (!milliseconds || milliseconds <= 0) return '';
  const totalSeconds = Math.round(milliseconds / 1000);
  const minutes = Math.floor(totalSeconds / 60);
  const seconds = totalSeconds % 60;
  return `${String(minutes).padStart(2, '0')}:${String(seconds).padStart(2, '0')}`;
}

/**
 * The list of background exports.
 *
 * The jobs run in the backend, so this panel only watches them: it polls
 * while something is running and stops as soon as everything is finished.
 */
export function ExportJobsPanel() {
  const { t } = useTranslation();
  const platform = usePlatform();
  const { toast } = useToast();
  const queryClient = useQueryClient();

  const jobsQuery = useQuery({
    queryKey: ['documents', 'exports'],
    queryFn: () => apiClient.listDocumentExports(),
    refetchInterval: (query) => {
      const jobs = query.state.data ?? [];
      const busy = jobs.some((job) => job.status === 'pending' || job.status === 'running');
      return busy ? 1000 : false;
    },
  });

  const cancelMutation = useMutation({
    mutationFn: (jobId: string) => apiClient.cancelDocumentExport(jobId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['documents', 'exports'] });
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (jobId: string) => apiClient.deleteDocumentExport(jobId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['documents', 'exports'] });
    },
  });

  const download = useCallback(
    async (job: DocumentExportJob) => {
      const filename = job.audio_name ?? `${job.title}.mp3`;
      try {
        const response = await fetch(apiClient.getDocumentExportAudioUrl(job.id));
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        const blob = await response.blob();

        await platform.filesystem.saveFile(filename, blob, [{ name: 'MP3', extensions: ['mp3'] }]);
        toast({ title: t('documents.exportSaved', { name: filename }) });
      } catch (error) {
        toast({
          title: t('documents.errorTitle'),
          description: error instanceof Error ? error.message : String(error),
          variant: 'destructive',
        });
      }
    },
    [platform.filesystem, t, toast],
  );

  const jobs = jobsQuery.data ?? [];

  return (
    <section>
      <h3 className="px-1 pb-2 text-xs font-semibold uppercase tracking-wide text-foreground/70">
        {t('documents.exports')}
      </h3>
      {jobs.length === 0 ? (
        <p className="px-1 text-sm text-foreground/70">{t('documents.emptyExports')}</p>
      ) : (
        <ul className="space-y-2">
          {jobs.map((job) => {
            const busy = job.status === 'pending' || job.status === 'running';
            return (
              <li key={job.id} className="rounded-lg border border-border/70 px-2.5 py-2">
                <div className="flex items-center gap-2">
                  <span className="min-w-0 flex-1 truncate text-xs font-medium">{job.title}</span>
                  <Badge
                    variant={STATUS_VARIANT[job.status]}
                    className={cn('shrink-0 text-xs', STATUS_CLASS[job.status])}
                  >
                    {t(`documents.exportStatus.${job.status}`)}
                  </Badge>
                </div>

                {busy ? (
                  <div className="mt-1.5 flex items-center gap-2">
                    <Progress value={Math.round(job.progress * 100)} className="h-1.5 flex-1" />
                    <span className="shrink-0 text-xs tabular-nums text-foreground/70">
                      {job.completed_chunks}/{job.total_chunks}
                    </span>
                  </div>
                ) : (
                  <p className="mt-1 truncate text-xs text-foreground/70">
                    {job.status === 'done'
                      ? [formatClock(job.duration_ms), formatBytes(job.audio_size)]
                          .filter(Boolean)
                          .join(' · ')
                      : (job.error ?? '')}
                  </p>
                )}

                <div className="mt-1.5 flex items-center justify-end gap-1">
                  {busy ? (
                    <Button
                      size="icon"
                      variant="ghost"
                      className="h-6 w-6"
                      aria-label={t('documents.exportCancel')}
                      onClick={() => cancelMutation.mutate(job.id)}
                    >
                      <X className="h-3.5 w-3.5" />
                    </Button>
                  ) : (
                    <Button
                      size="icon"
                      variant="ghost"
                      className="h-6 w-6"
                      aria-label={t('documents.exportDownload')}
                      disabled={job.status !== 'done'}
                      onClick={() => void download(job)}
                    >
                      {job.status === 'done' ? (
                        <Download className="h-3.5 w-3.5" />
                      ) : (
                        <Loader2 className="h-3.5 w-3.5 opacity-40" />
                      )}
                    </Button>
                  )}
                  <Button
                    size="icon"
                    variant="ghost"
                    className="h-6 w-6"
                    aria-label={t('documents.exportDelete')}
                    onClick={() => deleteMutation.mutate(job.id)}
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </Button>
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}

/**
 * The button that starts a background export of the open document.
 *
 * It is shown next to the reader's controls, because that is where the
 * reader already picked the voice and the pitch.  When the document has a
 * translation, a second button exports the translation instead.
 */
export function ExportDocumentButton({
  docId,
  profileId,
  pitch,
  disabled,
  translation,
}: {
  docId: string;
  profileId: string | null;
  pitch: number;
  disabled?: boolean;
  translation?: {
    model_name: string;
    source_language?: string | null;
    target_language: string;
  } | null;
}) {
  const { t } = useTranslation();
  const { toast } = useToast();
  const queryClient = useQueryClient();

  const startMutation = useMutation({
    mutationFn: (useTranslation: boolean) =>
      apiClient.startDocumentExport({
        doc_id: docId,
        profile_id: profileId,
        pitch: pitch || null,
        translate: useTranslation,
        translation_model: translation?.model_name ?? null,
        translation_source: translation?.source_language ?? null,
        translation_target: translation?.target_language ?? null,
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['documents', 'exports'] });
      toast({ title: t('documents.exportStarted') });
    },
    onError: (error: Error) => {
      toast({
        title: t('documents.errorTitle'),
        description: error.message,
        variant: 'destructive',
      });
    },
  });

  return (
    <div className="flex shrink-0 items-center gap-1">
      <Button
        size="sm"
        variant="ghost"
        disabled={disabled || startMutation.isPending}
        onClick={() => startMutation.mutate(false)}
        className={cn('shrink-0')}
      >
        {startMutation.isPending ? (
          <Loader2 className="mr-1.5 h-4 w-4 animate-spin" />
        ) : (
          <Download className="mr-1.5 h-4 w-4" />
        )}
        {t('documents.exportToMp3')}
      </Button>

      {translation && (
        <Button
          size="sm"
          variant="ghost"
          disabled={disabled || startMutation.isPending}
          onClick={() => startMutation.mutate(true)}
          className={cn('shrink-0')}
        >
          <Languages className="mr-1.5 h-4 w-4" />
          {t('documents.exportTranslationMp3')}
        </Button>
      )}
    </div>
  );
}
