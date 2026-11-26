import { Trash2 } from 'lucide-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Button } from '@/components/ui/button';
import { CircleButton } from '@/components/ui/circle-button';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog';
import { useToast } from '@/components/ui/use-toast';
import type { VoiceProfileResponse } from '@/lib/api/types';
import { useDeleteProfile } from '@/lib/hooks/useProfiles';

/**
 * Whether the user may delete this voice.
 *
 * The built-in presets are seeded again on every start, so deleting one
 * only makes it reappear on the next launch -- the button is hidden for
 * them instead of offering an action that does not stick.
 */
export function canDeleteVoice(profile: VoiceProfileResponse): boolean {
  return profile.voice_type !== 'preset';
}

interface DeleteVoiceButtonProps {
  profile: VoiceProfileResponse;
  /** `icon` is the small round button used in the voice cards and table rows. */
  variant?: 'icon' | 'button';
  /** Called after the voice is gone -- used to clear a selected row. */
  onDeleted?: () => void;
}

/**
 * Delete a voice the user created, with a confirmation step.
 *
 * The confirmation spells out that the generated audio goes with it, since
 * the backend drops the profile's generations and their files.
 */
export function DeleteVoiceButton({
  profile,
  variant = 'icon',
  onDeleted,
}: DeleteVoiceButtonProps) {
  const { t } = useTranslation();
  const { toast } = useToast();
  const [open, setOpen] = useState(false);
  const deleteProfile = useDeleteProfile();

  if (!canDeleteVoice(profile)) {
    return null;
  }

  const handleConfirm = () => {
    deleteProfile.mutate(profile.id, {
      onSuccess: () => {
        setOpen(false);
        toast({
          title: t('profiles.deleteDialog.deleted'),
          description: t('profiles.deleteDialog.deletedDescription', { name: profile.name }),
        });
        onDeleted?.();
      },
      onError: (error) => {
        toast({
          title: t('profiles.deleteDialog.deleteFailed'),
          description: error.message,
          variant: 'destructive',
        });
      },
    });
  };

  return (
    <>
      {variant === 'button' ? (
        <Button
          type="button"
          variant="outline"
          size="sm"
          onClick={() => setOpen(true)}
          className="text-destructive hover:text-destructive hover:border-destructive/50"
        >
          <Trash2 className="h-4 w-4 mr-2" />
          {t('profiles.deleteDialog.action')}
        </Button>
      ) : (
        <CircleButton
          icon={Trash2}
          onClick={(e) => {
            e.stopPropagation();
            setOpen(true);
          }}
          disabled={deleteProfile.isPending}
          aria-label={t('profiles.card.delete')}
          title={t('profiles.card.delete')}
        />
      )}

      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{t('profiles.deleteDialog.title')}</DialogTitle>
            <DialogDescription>
              {t('profiles.deleteDialog.body', { name: profile.name })}
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button variant="outline" onClick={() => setOpen(false)}>
              {t('common.cancel')}
            </Button>
            <Button
              variant="destructive"
              onClick={handleConfirm}
              disabled={deleteProfile.isPending}
            >
              {deleteProfile.isPending ? t('profiles.deleteDialog.deleting') : t('common.delete')}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}
