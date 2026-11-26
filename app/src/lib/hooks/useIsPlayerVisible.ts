import { useRouterState } from '@tanstack/react-router';
import { usePlayerStore } from '@/stores/playerStore';

/**
 * Whether the global bottom player is visible on the page you are on.
 *
 * The player belongs to the page that produced the audio, so it shows up on
 * that page only. The document reader and the capture viewer bring their own
 * player, so there the global bar would be a second, unrelated control.
 */
export function useIsPlayerVisible(): boolean {
  const audioUrl = usePlayerStore((state) => state.audioUrl);
  const originPath = usePlayerStore((state) => state.originPath);
  const routerState = useRouterState();
  const currentPath = routerState.location.pathname;

  if (!audioUrl) return false;
  return originPath === null || originPath === currentPath;
}
