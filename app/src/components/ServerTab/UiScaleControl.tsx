import { useTranslation } from 'react-i18next';
import { Button } from '@/components/ui/button';
import { Slider } from '@/components/ui/slider';
import { UI_SCALE_MAX, UI_SCALE_MIN, UI_SCALE_STEP, useUIStore } from '@/stores/uiStore';

/**
 * The control that makes the whole interface bigger or smaller.
 *
 * It changes the size of the root font, so every size in the app follows and
 * the layout keeps its proportions.
 */
export function UiScaleControl() {
  const { t } = useTranslation();
  const uiScale = useUIStore((s) => s.uiScale);
  const setUiScale = useUIStore((s) => s.setUiScale);

  const percent = Math.round(uiScale * 100);

  return (
    <div className="flex w-[260px] items-center gap-3">
      <Slider
        value={[percent]}
        min={UI_SCALE_MIN * 100}
        max={UI_SCALE_MAX * 100}
        step={UI_SCALE_STEP * 100}
        onValueChange={([value]) => setUiScale(value / 100)}
        aria-label={t('settings.general.uiScale.title')}
      />
      <span className="w-12 shrink-0 text-right text-xs tabular-nums text-foreground/70">
        {percent}%
      </span>
      {percent !== 100 && (
        <Button size="sm" variant="ghost" className="h-8 shrink-0 px-2" onClick={() => setUiScale(1)}>
          {t('settings.general.uiScale.reset')}
        </Button>
      )}
    </div>
  );
}
