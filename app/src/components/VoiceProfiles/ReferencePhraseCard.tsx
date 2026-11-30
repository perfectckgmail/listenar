import { BookOpen, RefreshCw } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { Button } from '@/components/ui/button';

interface ReferencePhraseCardProps {
  /** The passage the user should read out loud. */
  phrase: string;
  /** Asks for a different passage. */
  onNext: () => void;
  /** True when the phrase is not in the profile language and was substituted. */
  isFallback?: boolean;
}

/**
 * Shows the passage the user should read while recording a voice sample.
 *
 * It sits above the sample source tabs because it applies to all of them --
 * whether the audio comes from the microphone, the system, or a file the user
 * recorded elsewhere.
 */
export function ReferencePhraseCard({ phrase, onNext, isFallback = false }: ReferencePhraseCardProps) {
  const { t } = useTranslation();

  return (
    <div className="rounded-lg border border-accent/40 bg-accent/5 p-4 space-y-3">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2 text-sm font-medium">
          <BookOpen className="h-4 w-4 shrink-0 text-accent" />
          {t('profileForm.phrase.title')}
        </div>
        <Button
          type="button"
          variant="ghost"
          size="sm"
          onClick={onNext}
          className="h-7 shrink-0 gap-1.5"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          {t('profileForm.phrase.next')}
        </Button>
      </div>

      <p className="text-base leading-relaxed select-text">{phrase}</p>

      <p className="text-xs text-muted-foreground">{t('profileForm.phrase.hint')}</p>

      {isFallback && (
        <p className="text-xs text-amber-800 dark:text-amber-500">{t('profileForm.phrase.fallbackHint')}</p>
      )}
    </div>
  );
}
