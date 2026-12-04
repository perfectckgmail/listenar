import { useQueryClient } from '@tanstack/react-query';
import { useEffect, useRef } from 'react';
import { ToastAction } from '@/components/ui/toast';
import { useToast } from '@/components/ui/use-toast';
import { apiClient } from '@/lib/api/client';
import { useGenerationSettings } from '@/lib/hooks/useSettings';
import { condenseError } from '@/lib/utils/errorText';
import { useGenerationStore, type GenerationStage } from '@/stores/generationStore';
import { usePlayerStore } from '@/stores/playerStore';

interface GenerationStatusEvent {
  id: string;
  status: 'loading_model' | 'generating' | 'completed' | 'failed' | 'not_found';
  duration?: number;
  error?: string;
  source?: string;
  /** Overall completion in percent, 0-100. Absent when the backend cannot tell. */
  progress?: number;
  /** Which stage the generation is in. */
  progress_stage?: string;
  /** Chunks of the text already synthesized. */
  chunk_index?: number;
  /** Number of chunks the text was split into. */
  chunk_total?: number;
}

// Agent-initiated generations are played by the floating pill, not the
// main-window AudioPlayer. Skip autoplay here to avoid double-playback.
const AGENT_SOURCES = new Set(['mcp', 'rest']);

// How long the fallback keeps asking about a generation whose stream died.
// A long read can take minutes, so this is generous; it exists to stop the
// polling when the backend itself is gone.
const FALLBACK_POLL_INTERVAL_MS = 2000;
const FALLBACK_MAX_POLLS = 900;

function toStage(stage: string | undefined): GenerationStage {
  if (stage === 'loading_model' || stage === 'finalizing') return stage;
  return 'generating';
}

function isTerminal(status: string | undefined): boolean {
  return status === 'completed' || status === 'failed' || status === 'not_found';
}

/**
 * Subscribes to SSE for all pending generations. When a generation completes,
 * invalidates the history query, removes it from pending, and auto-plays
 * if the player is idle.
 *
 * A stream that drops does not end the tracking: the generation is still
 * running on the backend, and a row left spinning forever is worse than a
 * slow one. The hook falls back to polling the generation until it reaches a
 * terminal state.
 */
export function useGenerationProgress() {
  const queryClient = useQueryClient();
  const { toast } = useToast();
  const pendingIds = useGenerationStore((s) => s.pendingGenerationIds);
  const removePendingGeneration = useGenerationStore((s) => s.removePendingGeneration);
  const removePendingStoryAdd = useGenerationStore((s) => s.removePendingStoryAdd);
  const setProgress = useGenerationStore((s) => s.setProgress);
  const isPlaying = usePlayerStore((s) => s.isPlaying);
  const setAudioWithAutoPlay = usePlayerStore((s) => s.setAudioWithAutoPlay);
  const { settings: genSettings } = useGenerationSettings();
  const autoplayOnGenerate = genSettings?.autoplay_on_generate ?? false;

  // Keep refs to avoid stale closures in EventSource handlers
  const isPlayingRef = useRef(isPlaying);
  const autoplayRef = useRef(autoplayOnGenerate);
  isPlayingRef.current = isPlaying;
  autoplayRef.current = autoplayOnGenerate;

  // Track active EventSource instances
  const eventSourcesRef = useRef<Map<string, EventSource>>(new Map());
  // Ids a fallback poller is already watching
  const pollingRef = useRef<Set<string>>(new Set());

  // Unmount-only cleanup — close all SSE connections when the hook is torn down
  useEffect(() => {
    const sources = eventSourcesRef.current;
    const polling = pollingRef.current;
    return () => {
      for (const source of sources.values()) {
        source.close();
      }
      sources.clear();
      polling.clear();
    };
  }, []);

  useEffect(() => {
    const currentSources = eventSourcesRef.current;
    const polling = pollingRef.current;

    // Close SSE connections for IDs no longer pending
    for (const [id, source] of currentSources.entries()) {
      if (!pendingIds.has(id)) {
        source.close();
        currentSources.delete(id);
      }
    }
    for (const id of Array.from(polling)) {
      if (!pendingIds.has(id)) {
        polling.delete(id);
      }
    }

    const settle = (id: string, data: GenerationStatusEvent) => {
      currentSources.get(id)?.close();
      currentSources.delete(id);
      polling.delete(id);
      removePendingGeneration(id);

      queryClient.refetchQueries({ queryKey: ['history'] });

      if (data.status === 'completed') {
        // If this generation was queued for a story, add it now
        const storyId = removePendingStoryAdd(id);
        if (storyId) {
          apiClient
            .addStoryItem(storyId, { generation_id: id })
            .then(() => {
              queryClient.invalidateQueries({ queryKey: ['stories'] });
              queryClient.invalidateQueries({ queryKey: ['stories', storyId] });
              toast({
                title: 'Added to story',
                description: data.duration
                  ? `Audio generated (${data.duration.toFixed(2)}s) and added to story`
                  : 'Audio generated and added to story',
              });
            })
            .catch(() => {
              toast({
                title: 'Generation complete',
                description: 'Audio generated but failed to add to story',
                variant: 'destructive',
              });
            });
        }

        // Auto-play if enabled and nothing is currently playing.
        // Skip agent-initiated sources — the floating pill window
        // plays those itself.
        const isAgentSpeak = data.source ? AGENT_SOURCES.has(data.source) : false;
        if (autoplayRef.current && !isPlayingRef.current && !isAgentSpeak) {
          const genAudioUrl = apiClient.getAudioUrl(id);
          setAudioWithAutoPlay(genAudioUrl, id, '', '');
        }
        return;
      }

      removePendingStoryAdd(id);
      const condensed = condenseError(data.error || 'An error occurred during generation');
      toast({
        title: data.status === 'not_found' ? 'Generation not found' : 'Generation failed',
        description: condensed.truncated
          ? `${condensed.display}\n\n(${condensed.omitted} more characters — copy for the full error, or see Settings → Logs)`
          : condensed.display,
        variant: 'destructive',
        // Only offered when there is more to read than what is shown, so
        // the common short error keeps a plain toast.
        action: condensed.truncated ? (
          <ToastAction
            altText="Copy the full error text"
            onClick={() => {
              // Two ways this fails: the Clipboard API is absent outside
              // a secure context (property access throws), or writeText
              // rejects because permission was denied. The try/catch
              // covers both, so the click never becomes an unhandled
              // rejection and the user is told nothing was copied.
              void (async () => {
                try {
                  await navigator.clipboard.writeText(condensed.full);
                } catch {
                  toast({
                    title: 'Could not copy',
                    description: 'Clipboard unavailable. The full error is in Settings → Logs.',
                    variant: 'destructive',
                  });
                }
              })();
            }}
          >
            Copy
          </ToastAction>
        ) : undefined,
      });
    };

    const pollUntilTerminal = async (id: string) => {
      polling.add(id);
      for (let attempt = 0; attempt < FALLBACK_MAX_POLLS; attempt += 1) {
        await new Promise((resolve) => setTimeout(resolve, FALLBACK_POLL_INTERVAL_MS));
        // A new stream took over, or the id stopped being pending.
        if (currentSources.has(id) || !polling.has(id)) return;

        let snapshot: GenerationStatusEvent;
        try {
          snapshot = await apiClient.getGeneration(id);
        } catch {
          // The backend is unreachable; nothing more can be learned here.
          break;
        }
        if (isTerminal(snapshot.status)) {
          settle(id, snapshot);
          return;
        }
      }
      polling.delete(id);
      removePendingGeneration(id);
      queryClient.refetchQueries({ queryKey: ['history'] });
    };

    // Open SSE connections for new pending IDs
    for (const id of pendingIds) {
      if (currentSources.has(id) || polling.has(id)) continue;

      const url = apiClient.getGenerationStatusUrl(id);
      const source = new EventSource(url);

      source.onmessage = (event) => {
        try {
          const data: GenerationStatusEvent = JSON.parse(event.data);

          // The backend reports how far through the text it is, so a long
          // read does not look like a frozen spinner.
          if (typeof data.progress === 'number' && data.status !== 'completed') {
            setProgress(id, {
              percent: Math.max(0, Math.min(100, Math.round(data.progress))),
              stage: toStage(data.progress_stage),
              chunkIndex: data.chunk_index ?? 0,
              chunkTotal: data.chunk_total ?? 0,
            });
          }

          if (isTerminal(data.status)) {
            settle(id, data);
          }
        } catch {
          // Ignore parse errors from heartbeats etc
        }
      };

      source.onerror = () => {
        // The stream is gone but the generation may still be running, so keep
        // tracking it by polling. Dropping it here would leave the history row
        // spinning with no way to reach the audio that is about to exist.
        source.close();
        currentSources.delete(id);
        void pollUntilTerminal(id);
      };

      currentSources.set(id, source);
    }
  }, [
    pendingIds,
    removePendingGeneration,
    removePendingStoryAdd,
    queryClient,
    setProgress,
    toast,
    setAudioWithAutoPlay,
  ]);
}
