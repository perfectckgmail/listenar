import { useCallback, useEffect, useRef, useState } from 'react';
import { apiClient } from '@/lib/api/client';
import type { DocumentSentenceTiming, DocumentSession } from '@/lib/api/types';

interface ChunkAudio {
  buffer: AudioBuffer;
  timings: DocumentSentenceTiming[];
  durationMs: number;
  /** The pitch the chunk was synthesized with. */
  pitch: number;
}

/**
 * How many chunks to keep synthesized ahead of the one being played.
 *
 * One is not enough on a slow engine: the next chunk is only requested when
 * the current one starts, so every chunk boundary costs the full synthesis
 * time and the reading stutters. The backend serializes the synthesis itself,
 * so a deeper queue just keeps its pipeline full.
 */
const MIN_PREFETCH_AHEAD = 3;
const MAX_PREFETCH_AHEAD = 8;

interface ScheduledChunk {
  chunkIndex: number;
  /** Audio-context time the chunk starts at. */
  startTime: number;
  /** Seconds into the chunk where playback actually began. */
  offsetSeconds: number;
  timings: DocumentSentenceTiming[];
  duration: number;
}

export interface DocumentPlayerOptions {
  session: DocumentSession | null;
  profileId: string | null;
  /** Playback speed; 1 is the voice's natural pace. */
  rate: number;
  volume: number;
  /** Pitch shift in semitones, applied while the chunk is synthesized. */
  pitch: number;
  onSentenceChange?: (sentenceIndex: number) => void;
  onChunkChange?: (chunkIndex: number) => void;
  onProgress?: (sentenceIndex: number, offsetMs: number) => void;
  onEnded?: () => void;
  onError?: (message: string) => void;
}

export interface DocumentPlayer {
  isPlaying: boolean;
  isLoading: boolean;
  /** True while the reader waits for a chunk the engine has not finished. */
  isBuffering: boolean;
  /** How many times faster than real time the engine synthesizes; under 1 means gaps. */
  headroom: number | null;
  activeSentence: number;
  activeChunk: number;
  progressMs: number;
  play: () => Promise<void>;
  pause: () => void;
  stop: () => void;
  seekToSentence: (
    sentenceIndex: number,
    options?: { play?: boolean; session?: DocumentSession | null },
  ) => Promise<void>;
  markResumeSentence: (sentenceIndex: number, session: DocumentSession) => void;
  /**
   * Forget the synthesized chunks.
   *
   * The audio is baked into the text that was read, so a document that
   * changed -- a fresh translation, for instance -- needs its chunks
   * synthesized again.
   */
  invalidate: () => void;
  captureWindow: (
    rewindSeconds: number,
  ) => { start: number; end: number; startMs: number; endMs: number } | null;
}

/**
 * Play a document chunk by chunk while reporting which sentence is being
 * spoken.
 *
 * The engine synthesizes one chunk at a time (a paragraph), so playback is
 * scheduled on the Web Audio clock: the next chunk is fetched while the
 * current one plays and is scheduled to start the moment the current one
 * ends, which keeps the reading gapless.  The sentence timings come back
 * with the audio, so the highlight follows the voice rather than a timer.
 */
export function useDocumentPlayer(options: DocumentPlayerOptions): DocumentPlayer {
  const { session, rate, volume } = options;

  const contextRef = useRef<AudioContext | null>(null);
  const cacheRef = useRef<Map<number, ChunkAudio>>(new Map());
  const pendingRef = useRef<Map<number, Promise<ChunkAudio>>>(new Map());
  const sourceRef = useRef<AudioBufferSourceNode | null>(null);
  const gainRef = useRef<GainNode | null>(null);
  const scheduledRef = useRef<ScheduledChunk | null>(null);
  const frameRef = useRef<number | null>(null);
  const playingRef = useRef(false);
  const pausePositionRef = useRef<{ chunkIndex: number; offsetSeconds: number; sentenceIndex: number | null } | null>(
    null,
  );
  const generationRef = useRef(0);
  const activeSentenceRef = useRef(-1);
  const lastProgressMsRef = useRef(0);
  const activeDocIdRef = useRef<string | null>(null);
  // Elapsed audio time (ms) at the start of each chunk, so a sentence can be
  // placed on the document's timeline.
  const chunkElapsedRef = useRef<Map<number, number>>(new Map());
  // Measured speeds, in milliseconds per character: how long the engine took
  // to synthesize a chunk, and how long that chunk takes to play. Their ratio
  // is what decides how far ahead the reader has to synthesize to keep the
  // reading continuous.
  const synthMsPerCharRef = useRef<number | null>(null);
  const playMsPerCharRef = useRef<number | null>(null);
  const [isBuffering, setIsBuffering] = useState(false);
  const [headroom, setHeadroom] = useState<number | null>(null);

  // Scheduling and advancing call each other; the refs break the cycle so
  // neither callback has to be declared before the other.
  const scheduleRef = useRef<
    (chunkIndex: number, atTime: number, offsetSeconds?: number) => ScheduledChunk | null
  >(() => null);
  const advanceRef = useRef<() => Promise<void>>(async () => {});

  const [isPlaying, setIsPlaying] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const [activeSentence, setActiveSentence] = useState(-1);
  const [activeChunk, setActiveChunk] = useState(-1);
  const [progressMs, setProgressMs] = useState(0);

  const optionsRef = useRef(options);
  optionsRef.current = options;

  const ensureContext = useCallback(() => {
    if (!contextRef.current) {
      const context = new AudioContext();
      const gain = context.createGain();
      gain.connect(context.destination);
      contextRef.current = context;
      gainRef.current = gain;
    }
    return contextRef.current;
  }, []);

  const prefetchDepthRef = useRef(MIN_PREFETCH_AHEAD);

  const recordSpeeds = useCallback(
    (currentSession: DocumentSession, chunkIndex: number, synthMs: number, playSeconds: number) => {
      const chunk = currentSession.chunks[chunkIndex];
      const chars = chunk?.text.length ?? 0;
      if (chars < 20) return;

      const synthPerChar = synthMs / chars;
      const playPerChar = (playSeconds * 1000) / chars;
      if (synthPerChar <= 0 || playPerChar <= 0) return;

      // A running average, so one slow chunk does not swing the estimate.
      const blend = (previous: number | null, next: number) =>
        previous === null ? next : previous * 0.6 + next * 0.4;
      synthMsPerCharRef.current = blend(synthMsPerCharRef.current, synthPerChar);
      playMsPerCharRef.current = blend(playMsPerCharRef.current, playPerChar);

      // Above 1 the engine synthesizes faster than the text is spoken and a
      // few chunks of runway are enough. Below it the buffer drains, so ask
      // for as much as memory comfortably allows and let the reader say so.
      const ratio = playMsPerCharRef.current / synthMsPerCharRef.current;
      prefetchDepthRef.current = Math.min(
        MAX_PREFETCH_AHEAD,
        Math.max(MIN_PREFETCH_AHEAD, Math.ceil(2 / ratio) + 1),
      );
      setHeadroom(ratio);
    },
    [],
  );

  const loadChunk = useCallback(
    async (chunkIndex: number): Promise<ChunkAudio> => {
      const cached = cacheRef.current.get(chunkIndex);
      if (cached) {
        if (cached.pitch === (optionsRef.current.pitch ?? 0)) return cached;
        // Pitch is baked into the synthesized audio, so the whole cache
        // belongs to the previous setting.
        cacheRef.current.clear();
      }

      const pending = pendingRef.current.get(chunkIndex);
      if (pending) return pending;

      const request = (async () => {
        const currentSession = optionsRef.current.session;
        if (!currentSession) throw new Error('No document is open.');

        const startedAt = performance.now();
        const result = await apiClient.speakChunk({
          doc_id: currentSession.doc_id,
          chunk_index: chunkIndex,
          profile_id: optionsRef.current.profileId,
          pitch: optionsRef.current.pitch || null,
        });

        const context = ensureContext();
        const buffer = await context.decodeAudioData(await result.blob.arrayBuffer());
        const audio: ChunkAudio = {
          buffer,
          timings: result.timings,
          durationMs: result.durationMs,
          pitch: optionsRef.current.pitch ?? 0,
        };
        recordSpeeds(currentSession, chunkIndex, performance.now() - startedAt, buffer.duration);
        // A chunk that arrives after the reader moved on must not land in
        // the new document's cache.
        if (activeDocIdRef.current === currentSession.doc_id) {
          cacheRef.current.set(chunkIndex, audio);
        }
        return audio;
      })();

      pendingRef.current.set(chunkIndex, request);

    try {
      return await request;
    } finally {
      pendingRef.current.delete(chunkIndex);
    }
  }, [ensureContext, recordSpeeds]);

  const prefetchFrom = useCallback(
    (firstIndex: number, total: number) => {
      // Best effort: a chunk that fails to arrive early only costs a pause
      // when the reading reaches it.
      const depth = prefetchDepthRef.current;
      for (let index = firstIndex; index < Math.min(firstIndex + depth, total); index += 1) {
        void loadChunk(index).catch(() => {});
      }
    },
    [loadChunk],
  );

  const stopSources = useCallback(() => {
    if (sourceRef.current) {
      try {
        sourceRef.current.onended = null;
        sourceRef.current.stop();
      } catch {
        // The source may already have ended; nothing left to release.
      }
      sourceRef.current = null;
    }
    if (frameRef.current !== null) {
      cancelAnimationFrame(frameRef.current);
      frameRef.current = null;
    }
  }, []);

  const reportProgress = useCallback(() => {
    const context = contextRef.current;
    const scheduled = scheduledRef.current;
    if (!context || !scheduled) return;

    const elapsed = context.currentTime - scheduled.startTime;
    if (elapsed < 0) return;

    const localMs = Math.min(elapsed * 1000 * rate, scheduled.duration * 1000);
    lastProgressMsRef.current = localMs;
    setProgressMs(localMs);

    const timings = scheduled.timings;
    let sentence = timings.length ? timings[timings.length - 1].index : -1;
    for (const timing of timings) {
      if (localMs >= timing.start_ms && localMs < timing.end_ms) {
        sentence = timing.index;
        break;
      }
    }
    if (sentence >= 0 && sentence !== activeSentenceRef.current) {
      activeSentenceRef.current = sentence;
      setActiveSentence(sentence);
      optionsRef.current.onSentenceChange?.(sentence);
    }
    optionsRef.current.onProgress?.(sentence, Math.round(localMs));
  }, [rate]);

  const scheduleChunk = useCallback(
    (chunkIndex: number, atTime: number, offsetSeconds = 0): ScheduledChunk | null => {
      const context = ensureContext();
      const audio = cacheRef.current.get(chunkIndex);
      if (!audio) return null;

      const source = context.createBufferSource();
      source.buffer = audio.buffer;
      source.playbackRate.value = rate;
      // A faster voice is a higher voice; detuning by the same amount keeps
      // the pitch where the reader set it.
      source.detune.value = -1200 * Math.log2(rate);

      const gain = gainRef.current;
      if (gain) {
        gain.gain.value = volume;
        source.connect(gain);
      } else {
        source.connect(context.destination);
      }

      const startAt = Math.max(atTime, context.currentTime);
      source.start(startAt, offsetSeconds);

      const previous = scheduledRef.current;
      const elapsedStart = previous
        ? (chunkElapsedRef.current.get(previous.chunkIndex) ?? 0) +
          (previous.duration * 1000) / rate
        : 0;
      chunkElapsedRef.current.set(chunkIndex, elapsedStart);

      const scheduled: ScheduledChunk = {
        chunkIndex,
        startTime: startAt,
        offsetSeconds,
        timings: audio.timings,
        duration: audio.buffer.duration,
      };
      scheduledRef.current = scheduled;
      sourceRef.current = source;
      setActiveChunk(chunkIndex);
      optionsRef.current.onChunkChange?.(chunkIndex);

      source.onended = () => {
        if (sourceRef.current !== source) return;
        sourceRef.current = null;
        void advanceRef.current();
      };

      return scheduled;
    },
    [ensureContext, rate, volume],
  );

  const advance = useCallback(async () => {
    const currentSession = optionsRef.current.session;
    const scheduled = scheduledRef.current;
    if (!currentSession || !scheduled) return;

    const nextIndex = scheduled.chunkIndex + 1;
    if (nextIndex >= currentSession.chunks.length) {
      playingRef.current = false;
      setIsPlaying(false);
      optionsRef.current.onEnded?.();
      return;
    }

    let audio = cacheRef.current.get(nextIndex);
    if (!audio) {
      // The pipeline ran dry: the engine is not keeping up with the reading.
      // Say so instead of leaving a silent gap.
      setIsBuffering(true);
      try {
        audio = await loadChunk(nextIndex);
      } catch (error) {
        playingRef.current = false;
        setIsPlaying(false);
        optionsRef.current.onError?.(
          error instanceof Error ? error.message : 'Could not synthesize the next chunk.',
        );
        return;
      } finally {
        setIsBuffering(false);
      }
    }

    // Start where the finished chunk ended so the reading has no gap.
    const endTime = scheduled.startTime + scheduled.duration / rate;
    scheduleRef.current(nextIndex, endTime);

    prefetchFrom(nextIndex + 1, currentSession.chunks.length);
  }, [loadChunk, prefetchFrom, rate]);

  const startTicking = useCallback(() => {
    if (frameRef.current !== null) cancelAnimationFrame(frameRef.current);
    const tick = () => {
      if (!playingRef.current) return;
      reportProgress();
      frameRef.current = requestAnimationFrame(tick);
    };
    frameRef.current = requestAnimationFrame(tick);
  }, [reportProgress]);

  const play = useCallback(async () => {
    const currentSession = optionsRef.current.session;
    if (!currentSession || currentSession.chunks.length === 0) return;

    const context = ensureContext();
    if (context.state === 'suspended') await context.resume();

    const generation = generationRef.current + 1;
    generationRef.current = generation;

    const resumePoint = pausePositionRef.current;
    const chunkIndex = resumePoint?.chunkIndex ?? 0;

    setIsLoading(true);
    try {
      const audio = await loadChunk(chunkIndex);
      if (generationRef.current !== generation) return;

      // A remembered sentence is located inside the chunk that was just
      // synthesized; a plain pause resumes at the millisecond it stopped.
      let offsetSeconds = resumePoint?.offsetSeconds ?? 0;
      if (resumePoint?.sentenceIndex != null) {
        const timing = audio.timings.find((item) => item.index === resumePoint.sentenceIndex);
        if (timing) offsetSeconds = timing.start_ms / 1000;
      }

      stopSources();
      scheduledRef.current = null;
      scheduleRef.current(chunkIndex, context.currentTime + 0.06, offsetSeconds);
      playingRef.current = true;
      setIsPlaying(true);
      pausePositionRef.current = null;

      prefetchFrom(chunkIndex + 1, currentSession.chunks.length);

      startTicking();
    } catch (error) {
      playingRef.current = false;
      setIsPlaying(false);
      optionsRef.current.onError?.(
        error instanceof Error ? error.message : 'Could not synthesize this part of the document.',
      );
    } finally {
      setIsLoading(false);
    }
  }, [ensureContext, loadChunk, startTicking, stopSources, prefetchFrom]);

  const pause = useCallback(() => {
    const scheduled = scheduledRef.current;
    const context = contextRef.current;
    if (scheduled && context) {
      const elapsed = Math.max(0, context.currentTime - scheduled.startTime);
      pausePositionRef.current = {
        chunkIndex: scheduled.chunkIndex,
        offsetSeconds: scheduled.offsetSeconds + elapsed * rate,
        sentenceIndex: activeSentenceRef.current >= 0 ? activeSentenceRef.current : null,
      };
    }
    playingRef.current = false;
    setIsPlaying(false);
    stopSources();
  }, [rate, stopSources]);

  const stop = useCallback(() => {
    playingRef.current = false;
    pausePositionRef.current = null;
    setIsPlaying(false);
    stopSources();
    scheduledRef.current = null;
    activeSentenceRef.current = -1;
    setActiveSentence(-1);
    setActiveChunk(-1);
    setProgressMs(0);
  }, [stopSources]);

  const seekToSentence = useCallback(
    async (
      sentenceIndex: number,
      seekOptions: { play?: boolean; session?: DocumentSession | null } = {},
    ) => {
      // The caller may pass the session explicitly: right after opening a
      // document the hook still holds the previous one until the next render,
      // and resuming would then land in the wrong place.
      const currentSession = seekOptions.session ?? optionsRef.current.session;
      if (!currentSession) return;

      const sentence = currentSession.sentences.find((item) => item.index === sentenceIndex);
      if (!sentence) return;

      const chunk = currentSession.chunks[sentence.chunk_index];
      if (!chunk) return;

      const wasPlaying = playingRef.current;
      playingRef.current = false;
      stopSources();

      const generation = generationRef.current + 1;
      generationRef.current = generation;

      setIsLoading(true);
      try {
        const audio = await loadChunk(chunk.index);
        if (generationRef.current !== generation) return;

        const timing = audio.timings.find((item) => item.index === sentenceIndex);
        const offsetSeconds = timing ? timing.start_ms / 1000 : 0;

        scheduledRef.current = null;
        pausePositionRef.current = { chunkIndex: chunk.index, offsetSeconds, sentenceIndex };
        activeSentenceRef.current = sentenceIndex;
        setActiveSentence(sentenceIndex);

        if (seekOptions.play ?? wasPlaying) {
          const context = ensureContext();
          if (context.state === 'suspended') await context.resume();
          scheduleRef.current(chunk.index, context.currentTime + 0.06, offsetSeconds);
          playingRef.current = true;
          setIsPlaying(true);
          startTicking();
        }
      } catch (error) {
        optionsRef.current.onError?.(
          error instanceof Error ? error.message : 'Could not synthesize that part of the document.',
        );
      } finally {
        setIsLoading(false);
      }
    },
    [ensureContext, loadChunk, startTicking, stopSources],
  );

  /**
   * The passage that was read during the last `rewindSeconds`.
   *
   * The sentences of the chunk being played carry exact offsets; earlier
   * chunks are placed on the timeline by their elapsed time. The result is
   * the sentence range the reader would expect to keep, plus the same range
   * expressed in milliseconds so the snippet can carry a timecode.
   */
  const captureWindow = useCallback(
    (rewindSeconds: number): { start: number; end: number; startMs: number; endMs: number } | null => {
      const currentSession = optionsRef.current.session;
      const scheduled = scheduledRef.current;
      if (!currentSession || !scheduled) return null;

      const end = activeSentenceRef.current;
      if (end < 0) return null;

      const chunkStart = chunkElapsedRef.current.get(scheduled.chunkIndex) ?? 0;
      const now = chunkStart + lastProgressMsRef.current;
      const target = now - rewindSeconds * 1000;

      let start = end;
      let startMs = now;
      for (let index = end; index >= 0; index -= 1) {
        const sentence = currentSession.sentences[index];
        if (!sentence) break;

        const chunk = currentSession.chunks[sentence.chunk_index];
        const audio = chunk ? cacheRef.current.get(chunk.index) : undefined;
        const timing = audio?.timings.find((item) => item.index === index);

        let absoluteStart: number;
        if (timing && audio && chunk) {
          absoluteStart = (chunkElapsedRef.current.get(chunk.index) ?? 0) + timing.start_ms;
        } else if (chunk) {
          // Not synthesized yet: place the sentence by its share of the text.
          const total = currentSession.total_weight || 1;
          absoluteStart = (sentence.weight / total) * now;
        } else {
          absoluteStart = now;
        }

        if (absoluteStart < target) break;
        start = index;
        startMs = absoluteStart;
      }

      return { start, end, startMs: Math.max(0, Math.round(startMs)), endMs: Math.max(0, Math.round(now)) };
    },
    [],
  );

  /**
   * Forget the synthesized chunks and stop reading.
   *
   * The audio is baked into the text that was read, so a document that
   * changed -- a fresh translation, for instance -- needs its chunks
   * synthesized again.
   */
  const invalidate = useCallback(() => {
    cacheRef.current.clear();
    pendingRef.current.clear();
    stopSources();
    scheduledRef.current = null;
    playingRef.current = false;
    pausePositionRef.current = null;
    activeSentenceRef.current = -1;
    setActiveSentence(-1);
    setActiveChunk(-1);
    setProgressMs(0);
    setIsPlaying(false);
  }, [stopSources]);

  const markResumeSentence = useCallback((sentenceIndex: number, target: DocumentSession) => {    const sentence = target.sentences.find((item) => item.index === sentenceIndex);
    if (!sentence) return;
    const chunk = target.chunks[sentence.chunk_index];
    if (!chunk) return;

    // Remembered, not synthesized: the chunk is synthesized when the reader
    // actually presses play.
    pausePositionRef.current = { chunkIndex: chunk.index, offsetSeconds: 0, sentenceIndex };
    activeSentenceRef.current = sentenceIndex;
    setActiveSentence(sentenceIndex);
  }, []);

  useEffect(() => {
    scheduleRef.current = scheduleChunk;
    advanceRef.current = advance;
  }, [advance, scheduleChunk]);

  const docId = session?.doc_id;

  useEffect(() => {
    activeDocIdRef.current = docId ?? null;
    cacheRef.current.clear();
    pendingRef.current.clear();
    stopSources();
    scheduledRef.current = null;
    playingRef.current = false;
    pausePositionRef.current = null;
    activeSentenceRef.current = -1;
    setActiveSentence(-1);
    setActiveChunk(-1);
    setProgressMs(0);
    setIsPlaying(false);
  }, [docId, stopSources]);

  useEffect(() => {
    return () => {
      stopSources();
      void contextRef.current?.close();
    };
  }, [stopSources]);

  return {
    isPlaying,
    isLoading,
    /** True while the reader waits for a chunk the engine has not finished. */
    isBuffering,
    /** How many times faster than real time the engine synthesizes; under 1 means gaps. */
    headroom,
    activeSentence,
    activeChunk,
    progressMs,
    play,
    pause,
    stop,
    seekToSentence,
    markResumeSentence,
    invalidate,
    captureWindow,
  };
}
