import { useEffect } from 'react';
import { stepUiScale, useUIStore } from '@/stores/uiStore';

/**
 * Scale the interface and listen for the zoom shortcuts.
 *
 * Every size in the app is written in rem, so changing the size of the root
 * font scales the text, the padding and the boxes together: the layout keeps
 * its proportions instead of falling apart.
 *
 * The shortcuts follow the system conventions: Command (macOS) or Control
 * (Windows) with the plus and minus keys zooms in and out, and with the zero
 * key it goes back to the normal size.
 */
export function useUiScale() {
  const uiScale = useUIStore((state) => state.uiScale);
  const setUiScale = useUIStore((state) => state.setUiScale);

  useEffect(() => {
    document.documentElement.style.fontSize = `${16 * uiScale}px`;
  }, [uiScale]);

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if (!(event.metaKey || event.ctrlKey) || event.altKey) return;

      const target = event.target as HTMLElement | null;
      if (
        target &&
        (target.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(target.tagName))
      ) {
        return;
      }

      const key = event.key;
      if (key === '0') {
        event.preventDefault();
        setUiScale(1);
        return;
      }
      if (key === '+' || key === '=' || key === 'Add') {
        event.preventDefault();
        setUiScale(stepUiScale(useUIStore.getState().uiScale, 1));
        return;
      }
      if (key === '-' || key === '_' || key === 'Subtract') {
        event.preventDefault();
        setUiScale(stepUiScale(useUIStore.getState().uiScale, -1));
      }
    }

    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [setUiScale]);
}
