import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Loader2, Trash2 } from 'lucide-react';
import { useState } from 'react';
import { Trans, useTranslation } from 'react-i18next';
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from '@/components/ui/alert-dialog';
import { Button } from '@/components/ui/button';
import { useToast } from '@/components/ui/use-toast';
import { apiClient } from '@/lib/api/client';
import type { ModelStatus } from '@/lib/api/types';
import { MODEL_STATUS_QUERY_KEY } from '@/lib/hooks/useModelStatus';
import { formatModelSize } from '@/lib/utils/modelSize';

interface DeleteModelButtonProps {
  model: ModelStatus;
  /** `icon` is the small trash button used in the downloaded-models list. */
  variant?: 'button' | 'icon';
  /** Called after the weights are gone from disk. */
  onDeleted?: () => void;
}

/**
 * Delete the downloaded weights of one model.
 *
 * The confirmation repeats the size the model occupies, because the whole
 * point of deleting a model is giving that space back.
 *
 * A model that is currently loaded can be deleted too: the backend unloads
 * it before it removes the files, so the button stays usable and the dialog
 * says so instead of leaving a dead button behind.
 */
export function DeleteModelButton({
  model,
  variant = 'button',
  onDeleted,
}: DeleteModelButtonProps) {
  const { t } = useTranslation();
  const { toast } = useToast();
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);

  const mutation = useMutation({
    mutationFn: (modelName: string) => apiClient.deleteModel(modelName),
    onSuccess: async () => {
      toast({
        title: t('models.toast.deleted'),
        description: t('models.toast.deletedDescription', { name: model.display_name }),
      });
      setOpen(false);
      await queryClient.invalidateQueries({ queryKey: MODEL_STATUS_QUERY_KEY, refetchType: 'all' });
      await queryClient.refetchQueries({ queryKey: MODEL_STATUS_QUERY_KEY });
      onDeleted?.();
    },
    onError: (error: Error) => {
      toast({
        title: t('models.toast.deleteFailed'),
        description: error.message,
        variant: 'destructive',
      });
    },
  });

  const trigger = (
    <Button
      type="button"
      size="sm"
      variant={variant === 'icon' ? 'ghost' : 'outline'}
      onClick={() => setOpen(true)}
      disabled={mutation.isPending}
      title={t('models.actions.deleteModel')}
      className={variant === 'icon' ? 'h-7 w-7 p-0' : 'flex-1'}
      aria-label={t('models.actions.deleteModel')}
    >
      {mutation.isPending ? (
        <Loader2 className="h-4 w-4 animate-spin" />
      ) : (
        <Trash2 className="h-4 w-4" />
      )}
      {variant === 'button' && <span className="ml-2">{t('models.actions.deleteModel')}</span>}
    </Button>
  );

  return (
    <>
      {trigger}
      <AlertDialog open={open} onOpenChange={setOpen}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>{t('models.deleteDialog.title')}</AlertDialogTitle>
            <AlertDialogDescription>
              <Trans
                i18nKey="models.deleteDialog.body"
                values={{ name: model.display_name }}
                components={{ strong: <strong /> }}
              />
              {model.size_mb ? (
                <> {t('models.deleteDialog.sizeNote', { size: formatModelSize(model.size_mb) })}</>
              ) : null}
              {model.loaded && (
                <span className="block mt-1">{t('models.deleteDialog.loadedNote')}</span>
              )}
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>{t('common.cancel')}</AlertDialogCancel>
            <AlertDialogAction
              onClick={() => mutation.mutate(model.model_name)}
              disabled={mutation.isPending}
              className="bg-destructive text-destructive-foreground hover:bg-destructive/90"
            >
              {mutation.isPending ? (
                <>
                  <Loader2 className="h-4 w-4 mr-2 animate-spin" />
                  {t('models.deleteDialog.deleting')}
                </>
              ) : (
                t('common.delete')
              )}
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </>
  );
}
