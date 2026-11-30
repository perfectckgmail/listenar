import { RotateCcw } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { ALL_LANGUAGES } from '@/lib/constants/languages';

interface TranslationStatusProps {
  /** The language the text is in, or null when it is the original. */
  language: string | null;
  /** Called when the reader asks for the original wording back. */
  onRestore?: () => void;
}

/**
 * Says that the text was translated, and offers the original back.
 *
 * The badge stays visible after the translation controls are put away, so the
 * reader can still tell that the text in the box is a translation.
 */
export function TranslationStatus({ language, onRestore }: TranslationStatusProps) {
  const { t } = useTranslation();
  if (!language) return null;

  const name = ALL_LANGUAGES[language as keyof typeof ALL_LANGUAGES] ?? language;

  return (
    <div className="flex items-center gap-2">
      <Badge variant="secondary" className="text-xs">
        {t('translation.appliedTo', { language: name })}
      </Badge>
      {onRestore && (
        <Button type="button" size="sm" variant="ghost" className="h-7 text-xs" onClick={onRestore}>
          <RotateCcw className="mr-1 h-3 w-3" />
          {t('translation.restore')}
        </Button>
      )}
    </div>
  );
}
