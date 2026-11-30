import { useTranslation } from 'react-i18next';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog';
import { Button } from '@/components/ui/button';
import type { TranslationModelInfo } from '@/lib/api/types';

interface TranslationDownloadDialogProps {
  /** The model that is missing; null keeps the dialog closed. */
  model: TranslationModelInfo | null;
  /** Whether the download has already been started. */
  downloading?: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}

/**
 * Asks before a missing translation model is fetched.
 *
 * The app never downloads anything on its own, so the reader says how much
 * disk space the model needs and lets the reader decide: cancel goes back
 * to what they were doing, confirm fetches the model and continues.
 */
export function TranslationDownloadDialog({
  model,
  downloading,
  onConfirm,
  onCancel,
}: TranslationDownloadDialogProps) {
  const { t } = useTranslation();

  return (
    <Dialog open={!!model} onOpenChange={(open) => !open && onCancel()}>
      <DialogContent className="max-w-md">
        <DialogHeader>
          <DialogTitle>{t('translation.download.title')}</DialogTitle>
          <DialogDescription>
            {model
              ? t('translation.download.description', {
                  name: model.display_name,
                  size: model.size_mb >= 1024
                    ? `${(model.size_mb / 1024).toFixed(2)} GB`
                    : `${model.size_mb} MB`,
                })
              : ''}
          </DialogDescription>
        </DialogHeader>
        <DialogFooter>
          <Button type="button" variant="secondary" onClick={onCancel} disabled={downloading}>
            {t('translation.download.cancel')}
          </Button>
          <Button type="button" onClick={onConfirm} disabled={downloading}>
            {downloading ? t('translation.download.downloading') : t('translation.download.confirm')}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
