import { invoke } from '@tauri-apps/api/core';
import { useEffect } from 'react';
import { useDictationReadiness } from '@/lib/hooks/useDictationReadiness';
import { useCaptureSettings } from '@/lib/hooks/useSettings';
import { usePlatform } from '@/platform/PlatformContext';

/**
 * Spawn (or quiet) the global hotkey monitor based on the saved
 * `capture_settings.hotkey_enabled` flag and the recording readiness gates,
 * and keep its bindings in sync with the user's chord choices.
 *
 * Boot sequence:
 *  - hotkey_enabled = false OR a recording gate is missing → call
 *    `disable_hotkey` (no-op if monitor was never spawned). Crucially, we do
 *    *not* call `enable_hotkey` in this state, so the macOS Input Monitoring
 *    TCC prompt is never triggered for users who haven't opted in, AND the
 *    chord physically can't fire when models aren't downloaded — preventing
 *    the "stuck pill" failure mode where dictation triggers but has nowhere
 *    to land.
 *  - hotkey_enabled = true AND recording gates green → call `enable_hotkey` with
 *    the saved chords. This creates the CGEventTap and triggers the TCC
 *    prompt on first opt-in. Re-runs whenever a gate flips green (e.g. the
 *    user finishes downloading Whisper in another tab) so the chord
 *    auto-arms without making the user toggle off/on.
 *
 * The reader's capture chord is armed independently of the dictation gates:
 * keeping a passage needs no STT/LLM model, only the same keytap, so a
 * reader-only install can capture snippets without ever downloading Whisper.
 * The dictation chords are handed to the monitor as empty key sets while the
 * gates are red, which leaves them unbound instead of live-but-useless.
 *
 * Call once from the main app shell.
 */
export function useChordSync() {
  const platform = usePlatform();
  const { settings } = useCaptureSettings();
  const { canRecord } = useDictationReadiness();
  const enabled = settings?.hotkey_enabled;
  const snippetEnabled = settings?.snippet_capture_enabled ?? true;

  // Chords are carried into the effect as spec strings so a
  // referentially-new array with the same content doesn't fire a redundant
  // invoke on every settings refetch.
  const pushSpec = (settings?.chord_push_to_talk_keys ?? []).join(',');
  const toggleSpec = (settings?.chord_toggle_to_talk_keys ?? []).join(',');
  const snippetSpec = (settings?.chord_capture_snippet_keys ?? []).join(',');

  useEffect(() => {
    if (!platform.metadata.isTauri) return;
    if (enabled === undefined || !pushSpec || !toggleSpec) return;

    const dictationArmed = enabled && canRecord;
    const snippetArmed = enabled && snippetEnabled && snippetSpec.length > 0;

    if (!dictationArmed && !snippetArmed) {
      invoke('disable_hotkey').catch((err) => {
        console.warn('[chord-sync] disable_hotkey failed:', err);
      });
      return;
    }

    const args = {
      pushToTalk: dictationArmed ? pushSpec.split(',') : [],
      toggleToTalk: dictationArmed ? toggleSpec.split(',') : [],
      captureSnippet: snippetArmed ? snippetSpec.split(',') : [],
    };
    invoke('enable_hotkey', args).catch((err) => {
      console.warn('[chord-sync] enable_hotkey failed:', err);
    });
  }, [
    platform.metadata.isTauri,
    enabled,
    canRecord,
    snippetEnabled,
    pushSpec,
    toggleSpec,
    snippetSpec,
  ]);
}
