import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Button } from '@/components/ui/button';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog';
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select';
import type { MissingModelPrompt } from '@/lib/hooks/useGenerationForm';

interface ModelMissingDialogProps {
  /** The model that is not on the disk; null keeps the dialog closed. */
  prompt: MissingModelPrompt | null;
  /** Read the text with the chosen model that is already on the disk. */
  onUseLocalModel: (value: string) => void;
  /** Fetch the missing model, then read the text. */
  onDownload: () => void;
  /** Leave the text alone. */
  onCancel: () => void;
}

/**
 * Asks what to do when the model that would read the text is not on the disk.
 *
 * The app never fetches anything on its own, so the reader is told what is
 * missing and how much space it needs, and then decides: read the text with
 * a model that is already here, or fetch this one first.  Nothing happens
 * until one of the two is chosen.
 */
export function ModelMissingDialog({
  prompt,
  onUseLocalModel,
  onDownload,
  onCancel,
}: ModelMissingDialogProps) {
  const { t } = useTranslation();
  // A new prompt starts with the first local model already chosen, so the
  // reader can go straight ahead.  The caller gives the dialog a key per
  // model, so a new prompt is a new dialog.
  const [chosen, setChosen] = useState(() => prompt?.alternatives[0]?.value ?? '');

  const alternatives = prompt?.alternatives ?? [];
  // The backend only knows how big a model is once it is on the disk, so the
  // space it needs is left out when that number is not known.
  const knownSize = prompt?.sizeMb ? prompt.sizeMb : null;

  return (
    <Dialog open={!!prompt} onOpenChange={(open) => !open && onCancel()}>
      <DialogContent className="max-w-md">
        <DialogHeader>
          <DialogTitle>{t('generation.modelMissing.title')}</DialogTitle>
          <DialogDescription>
            {prompt
              ? knownSize
                ? t('generation.modelMissing.descriptionWithSize', {
                    name: prompt.displayName,
                    size:
                      knownSize >= 1024 ? `${(knownSize / 1024).toFixed(2)} GB` : `${knownSize} MB`,
                  })
                : t('generation.modelMissing.description', { name: prompt.displayName })
              : ''}
          </DialogDescription>
        </DialogHeader>

        {alternatives.length > 0 ? (
          <div className="flex flex-col gap-2">
            <label className="text-xs text-muted-foreground" htmlFor="local-model">
              {t('generation.modelMissing.chooseLocal')}
            </label>
            <Select value={chosen} onValueChange={setChosen}>
              <SelectTrigger id="local-model" className="h-9 w-full text-sm">
                <SelectValue placeholder={t('generation.modelMissing.localPlaceholder')} />
              </SelectTrigger>
              <SelectContent>
                {alternatives.map((option) => (
                  <SelectItem key={option.modelName} value={option.value} className="text-sm">
                    {option.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
        ) : (
          <p className="text-sm text-muted-foreground">
            {t('generation.modelMissing.noLocalModel')}
          </p>
        )}

        <DialogFooter>
          <Button type="button" variant="secondary" onClick={onCancel}>
            {t('generation.modelMissing.cancel')}
          </Button>
          <Button type="button" variant="outline" onClick={onDownload}>
            {t('generation.modelMissing.download')}
          </Button>
          <Button type="button" disabled={!chosen} onClick={() => onUseLocalModel(chosen)}>
            {t('generation.modelMissing.useLocal')}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
