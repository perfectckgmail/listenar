import { debug } from '@/lib/utils/debug';

/**
 * One AudioContext shared by every WebAudio player in the app.
 *
 * WebKit starts an AudioContext suspended and only lets it run once the
 * document has been activated by a user gesture. A context that stays
 * suspended makes playback silent: the clock never advances, so nothing is
 * ever handed to the speaker, and no error is raised anywhere. wavesurfer's
 * WebAudio backend never resumes the context on its own, so the app has to
 * do it.
 *
 * The context is therefore created inside the first user gesture -- the only
 * moment WebKit lets it start -- and every later gesture resumes it again in
 * case the system suspended it while the app was in the background.
 */

let sharedContext: AudioContext | null = null;

/**
 * Return the shared audio context, creating it on first use.
 *
 * @returns The shared context, or null when the platform has none.
 */
export function getAudioContext(): AudioContext | null {
  if (sharedContext) {
    return sharedContext;
  }
  if (typeof window === 'undefined' || typeof AudioContext === 'undefined') {
    return null;
  }
  try {
    sharedContext = new AudioContext();
  } catch (error) {
    debug.error('Failed to create the audio context:', error);
    sharedContext = null;
  }
  return sharedContext;
}

/**
 * Start a suspended context.
 *
 * Calling this outside a user gesture may not be enough for WebKit to
 * accept it, so the gesture listeners call it as well.
 */
export function resumeAudioContext(context: AudioContext | null): void {
  if (!context || context.state !== 'suspended') {
    return;
  }
  void context.resume().catch((error) => {
    debug.error('Failed to resume the audio context:', error);
  });
}

/**
 * Create and resume the shared context on every user gesture.
 *
 * The context is created here rather than when the player mounts, because
 * the player mounts after the click that asked for the playback, and a
 * context created outside of that gesture stays suspended.
 *
 * @returns A function that removes the listeners again.
 */
export function unlockAudioContextOnGesture(): () => void {
  const onGesture = () => {
    resumeAudioContext(getAudioContext());
  };

  window.addEventListener('pointerdown', onGesture);
  window.addEventListener('keydown', onGesture);

  return () => {
    window.removeEventListener('pointerdown', onGesture);
    window.removeEventListener('keydown', onGesture);
  };
}
