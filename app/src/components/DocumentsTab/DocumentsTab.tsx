import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { listen } from '@tauri-apps/api/event';
import { open } from '@tauri-apps/plugin-dialog';
import {
  BookOpen,
  ChevronLeft,
  ChevronRight,
  FileText,
  Loader2,
  Pause,
  Play,
  Scissors,
  Trash2,
  TriangleAlert,
  Volume2,
} from 'lucide-react';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { DocumentText } from '@/components/DocumentsTab/DocumentText';
import {
  ExportDocumentButton,
  ExportJobsPanel,
} from '@/components/DocumentsTab/ExportJobsPanel';
import { TranslationPanel } from '@/components/Translation/TranslationPanel';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import {
  Dialog,
  DialogContent,
  DialogDescription,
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
import { Slider } from '@/components/ui/slider';
import { useToast } from '@/components/ui/use-toast';
import { apiClient } from '@/lib/api/client';
import type { DocumentSession, Snippet } from '@/lib/api/types';
import { DOCUMENT_EXTENSIONS } from '@/lib/constants/documents';
import { useDocumentPlayer } from '@/lib/hooks/useDocumentPlayer';
import { useCaptureSettings } from '@/lib/hooks/useSettings';
import { cn } from '@/lib/utils/cn';
import { usePlatform } from '@/platform/PlatformContext';
import { useDocumentDropStore } from '@/stores/documentDropStore';

const RATE_MIN = 0.5;
const RATE_MAX = 2;
const RATE_STEP = 0.05;

/** The passage a capture keeps, expressed both in sentences and in time. */
interface SnippetRange {
  start: number;
  end: number;
  startMs: number;
  endMs: number;
}

function formatClock(milliseconds: number): string {
  const totalSeconds = Math.max(0, Math.round(milliseconds / 1000));
  const minutes = Math.floor(totalSeconds / 60);
  const seconds = totalSeconds % 60;
  return `${String(minutes).padStart(2, '0')}:${String(seconds).padStart(2, '0')}`;
}

export function DocumentsTab() {
  const { t } = useTranslation();
  const platform = usePlatform();
  const { toast } = useToast();
  const queryClient = useQueryClient();

  const [session, setSession] = useState<DocumentSession | null>(null);
  const [profileId, setProfileId] = useState<string | null>(null);
  const [rate, setRate] = useState(1);
  const [volume, setVolume] = useState(1);
  const [pitch, setPitch] = useState(0);
  const [snippetOpen, setSnippetOpen] = useState(false);
  const [snippetRange, setSnippetRange] = useState<SnippetRange | null>(null);
  const [viewingSnippet, setViewingSnippet] = useState<{ title: string; content: string } | null>(
    null,
  );
  const [customized, setCustomized] = useState(false);
  // The language the document is read in.  It is the target language while
  // the document is translated, and null while it is read as it is.
  const [readingLanguage, setReadingLanguage] = useState<string | null>(null);
  const progressTimer = useRef<number | null>(null);

  const { settings: captureSettings } = useCaptureSettings();
  const rewindSeconds = captureSettings?.snippet_rewind_seconds ?? 15;

  const historyQuery = useQuery({
    queryKey: ['documents', 'history'],
    queryFn: () => apiClient.listDocuments(),
  });

  const profilesQuery = useQuery({
    queryKey: ['profiles'],
    queryFn: () => apiClient.listProfiles(),
  });

  const snippetsQuery = useQuery({
    queryKey: ['documents', 'snippets'],
    queryFn: () => apiClient.listSnippets(),
  });

  const memoryQuery = useQuery({
    queryKey: ['documents', 'memory'],
    queryFn: () => apiClient.getMemoryPressure(),
    refetchInterval: 20_000,
  });

  const memoryVerdict = memoryQuery.data?.verdict;
  const memoryFreePercent = memoryQuery.data?.free_percent ?? null;

  const saveProgress = useMutation({
    mutationFn: (payload: Parameters<typeof apiClient.saveDocumentProgress>[0]) =>
      apiClient.saveDocumentProgress(payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['documents', 'history'] });
    },
  });

  const customizedRef = useRef(false);
  customizedRef.current = customized;

  const player = useDocumentPlayer({
    session,
    profileId,
    rate,
    volume,
    pitch,
    onError: (message) => {
      toast({ title: t('documents.errorTitle'), description: message, variant: 'destructive' });
    },
    onProgress: (sentenceIndex, offsetMs) => {
      if (progressTimer.current !== null) return;
      progressTimer.current = window.setTimeout(() => {
        progressTimer.current = null;
        if (!session) return;
        saveProgress.mutate({
          doc_id: session.doc_id,
          sentence_index: Math.max(0, sentenceIndex),
          offset_ms: offsetMs,
          rate,
          volume,
          pitch,
          profile_id: profileId,
          customized: customizedRef.current,
        });
      }, 1200);
    },
  });

  useEffect(() => {
    const profiles = profilesQuery.data;
    if (!profiles || profiles.length === 0) return;
    const cloned = profiles.find((profile) => profile.voice_type === 'cloned') ?? profiles[0];
    if (!profileId) setProfileId(cloned.id);
  }, [profileId, profilesQuery.data]);

  /**
   * The voices that can read the language the document is in.
   *
   * A translated document is read in its target language, so the voice has
   * to be able to speak it -- a Chinese Kokoro preset cannot read English
   * text out loud.
   */
  const readableProfiles = useMemo(() => {
    const all = profilesQuery.data ?? [];
    if (!readingLanguage) return all;
    const matching = all.filter((profile) =>
      (profile.speaks_languages ?? []).includes(readingLanguage),
    );
    // Nothing matches: keep the full list rather than an empty picker.
    return matching.length > 0 ? matching : all;
  }, [profilesQuery.data, readingLanguage]);

  useEffect(() => {
    if (!readingLanguage) return;
    if (readableProfiles.some((profile) => profile.id === profileId)) return;
    const next = readableProfiles[0];
    if (!next) return;
    setProfileId(next.id);
    setCustomized(true);
  }, [profileId, readableProfiles, readingLanguage]);

  const openDocument = useCallback(
    async (path: string) => {
      try {
        const opened = await apiClient.extractDocument(path);
        player.stop();
        setSession(opened);

        const record = historyQuery.data?.find((item) => item.doc_id === opened.doc_id);
        if (record) {
          setRate(record.rate ?? 1);
          setVolume(record.volume ?? 1);
          setPitch(record.pitch ?? 0);
          if (record.profile_id) setProfileId(record.profile_id);
          // The reading position is remembered, not synthesized: the chunk is
          // produced when the reader presses play.
          if (record.sentence_index > 0) {
            player.markResumeSentence(record.sentence_index, opened);
          }
        }
      } catch (error) {
        toast({
          title: t('documents.errorTitle'),
          description: error instanceof Error ? error.message : String(error),
          variant: 'destructive',
        });
      }
    },
    [historyQuery.data, player, t, toast],
  );

  const pickDocument = useCallback(async () => {
    if (!platform.metadata.isTauri) return;
    try {
      const selected = await open({
        multiple: false,
        directory: false,
        filters: [{ name: t('documents.fileFilter'), extensions: [...DOCUMENT_EXTENSIONS] }],
      });
      const path = Array.isArray(selected) ? selected[0] : selected;
      if (path) await openDocument(path);
    } catch (error) {
      toast({
        title: t('documents.errorTitle'),
        description: error instanceof Error ? error.message : String(error),
        variant: 'destructive',
      });
    }
  }, [openDocument, platform.metadata.isTauri, t, toast]);

  // A document dropped on the app arrives here from anywhere in the UI.
  const pendingPath = useDocumentDropStore((state) => state.pendingPath);
  const setPendingPath = useDocumentDropStore((state) => state.setPendingPath);

  useEffect(() => {
    if (!pendingPath) return;
    setPendingPath(null);
    void openDocument(pendingPath);
  }, [pendingPath, openDocument, setPendingPath]);

  const groupedSnippets = useMemo(() => {
    const groups = new Map<string, Snippet[]>();
    for (const snippet of snippetsQuery.data ?? []) {
      const list = groups.get(snippet.source_title) ?? [];
      list.push(snippet);
      groups.set(snippet.source_title, list);
    }
    return [...groups.entries()];
  }, [snippetsQuery.data]);

  const snippetText = useMemo(() => {
    if (!session || !snippetRange) return '';
    return session.sentences
      .slice(snippetRange.start, snippetRange.end + 1)
      .map((sentence) => sentence.display_text)
      .join('')
      .trim();
  }, [session, snippetRange]);

  /**
   * Keep the passage that was read during the last `rewindSeconds`.
   *
   * The window is measured on the document's own timeline, so it covers the
   * sentences the voice actually spoke — including the ones in earlier
   * chunks, which are placed by their elapsed time.
   *
   * `player.captureWindow` is a stable callback; depending on the whole
   * `player` object would rebuild this on every render and churn the global
   * chord listener below.
   */
  const captureWindow = player.captureWindow;
  const openSnippetPanel = useCallback(() => {
    if (!session) return;
    const captured = captureWindow(rewindSeconds);
    if (!captured) {
      toast({
        title: t('documents.snippetNothingRead'),
        description: t('documents.snippetNothingReadDescription'),
      });
      return;
    }
    setSnippetRange(captured);
    setSnippetOpen(true);
  }, [captureWindow, rewindSeconds, session, t, toast]);

  // The global capture chord: the reader keeps the passage it just read
  // without touching the window.
  useEffect(() => {
    if (!platform.metadata.isTauri) return;
    let active = true;
    const off = listen('capture-snippet', () => {
      if (!active) return;
      openSnippetPanel();
    });
    return () => {
      active = false;
      void off.then((unlisten) => unlisten());
    };
  }, [openSnippetPanel, platform.metadata.isTauri]);

  const adjustSnippetRange = useCallback(
    (delta: { start?: number; end?: number }) => {
      setSnippetRange((current) => {
        if (!current || !session) return current;
        const lastIndex = session.sentences.length - 1;
        const start = Math.max(0, Math.min(current.start + (delta.start ?? 0), current.end));
        const end = Math.min(lastIndex, Math.max(current.end + (delta.end ?? 0), start));
        return { ...current, start, end };
      });
    },
    [session],
  );

  const captureSnippet = useCallback(async () => {
    if (!session || !snippetRange) return;
    try {
      await apiClient.createSnippet({
        doc_id: session.doc_id,
        start_sentence: snippetRange.start,
        end_sentence: snippetRange.end,
        start_ms: snippetRange.startMs,
        end_ms: snippetRange.endMs,
        voice_profile: profileId,
        rate,
      });
      setSnippetRange(null);
      setSnippetOpen(false);
      void queryClient.invalidateQueries({ queryKey: ['documents', 'snippets'] });
      toast({ title: t('documents.snippetSaved') });
    } catch (error) {
      toast({
        title: t('documents.errorTitle'),
        description: error instanceof Error ? error.message : String(error),
        variant: 'destructive',
      });
    }
  }, [profileId, queryClient, rate, session, snippetRange, t, toast]);

  const openSnippetFile = useCallback(
    async (snippet: Snippet) => {
      try {
        const content = await apiClient.readSnippet(snippet.id);
        setViewingSnippet({ title: snippet.source_title, content });
      } catch (error) {
        toast({
          title: t('documents.errorTitle'),
          description: error instanceof Error ? error.message : String(error),
          variant: 'destructive',
        });
      }
    },
    [t, toast],
  );

  const forgetDocument = useCallback(
    async (docId: string) => {
      await apiClient.forgetDocument(docId);
      void queryClient.invalidateQueries({ queryKey: ['documents', 'history'] });
    },
    [queryClient],
  );

  const deleteSnippet = useCallback(
    async (snippetId: string) => {
      await apiClient.deleteSnippet(snippetId);
      void queryClient.invalidateQueries({ queryKey: ['documents', 'snippets'] });
    },
    [queryClient],
  );

  const activeSentence = player.activeSentence;
  const totalSentences = session?.sentences.length ?? 0;

  return (
    <div className="flex h-full min-h-0">
      <aside className="flex w-[300px] shrink-0 flex-col gap-4 overflow-y-auto border-r border-border pr-4">
        <div className="flex items-center justify-between pt-2">
          <h2 className="px-1 text-lg font-bold">{t('documents.title')}</h2>
          <Button size="sm" variant="secondary" onClick={pickDocument}>
            <FileText className="mr-1.5 h-4 w-4" />
            {t('documents.open')}
          </Button>
        </div>

        <section>
          <h3 className="px-1 pb-2 text-xs font-semibold uppercase tracking-wide text-muted-foreground/70">
            {t('documents.history')}
          </h3>
          {(historyQuery.data ?? []).length === 0 ? (
            <p className="px-1 text-sm text-muted-foreground/70">{t('documents.emptyHistory')}</p>
          ) : (
            <ul className="space-y-1">
              {(historyQuery.data ?? []).map((record) => (
                <li key={record.doc_id} className="group flex items-center gap-1">
                  <button
                    type="button"
                    onClick={() => void openDocument(record.path)}
                    className={cn(
                      'flex min-w-0 flex-1 items-center gap-2 rounded-lg px-2.5 py-2 text-left text-sm transition-colors',
                      session?.doc_id === record.doc_id
                        ? 'bg-accent/15 text-foreground'
                        : 'text-foreground/80 hover:bg-foreground/[0.06]',
                    )}
                  >
                    <BookOpen className="h-4 w-4 shrink-0 text-muted-foreground" />
                    <span className="min-w-0 flex-1 truncate">{record.title}</span>
                    {record.sentence_index > 0 && (
                      <Badge variant="secondary" className="shrink-0 text-xs">
                        {formatClock(record.offset_ms)}
                      </Badge>
                    )}
                  </button>
                  <button
                    type="button"
                    aria-label={t('documents.forget')}
                    onClick={() => void forgetDocument(record.doc_id)}
                    className="shrink-0 rounded p-1.5 text-muted-foreground/50 opacity-0 transition-opacity hover:text-destructive group-hover:opacity-100"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section>
          <h3 className="px-1 pb-2 text-xs font-semibold uppercase tracking-wide text-muted-foreground/70">
            {t('documents.snippets')}
          </h3>
          {groupedSnippets.length === 0 ? (
            <p className="px-1 text-sm text-muted-foreground/70">{t('documents.emptySnippets')}</p>
          ) : (
            <ul className="space-y-2">
              {groupedSnippets.map(([title, items]) => (
                <li key={title}>
                  <p className="px-1 pb-1 text-xs font-medium text-muted-foreground/80">{title}</p>
                  <ul className="space-y-0.5">
                    {items.map((snippet) => (
                      <li key={snippet.id} className="group flex items-start gap-1">
                        <button
                          type="button"
                          onClick={() => void deleteSnippet(snippet.id)}
                          className="shrink-0 rounded p-1.5 text-muted-foreground/40 opacity-0 transition-opacity hover:text-destructive group-hover:opacity-100"
                          aria-label={t('documents.deleteSnippet')}
                        >
                          <Trash2 className="h-3 w-3" />
                        </button>
                        <button
                          type="button"
                          onDoubleClick={() => void openSnippetFile(snippet)}
                          title={t('documents.openSnippetHint')}
                          className="min-w-0 flex-1 rounded px-1 py-1 text-left text-xs text-foreground/70 hover:bg-foreground/[0.06]"
                        >
                          <span className="block truncate">{snippet.preview}</span>
                          <span className="block truncate text-xs tabular-nums text-muted-foreground/60">
                            {formatClock(snippet.start_ms)}–{formatClock(snippet.end_ms)}
                          </span>
                        </button>
                      </li>
                    ))}
                  </ul>
                </li>
              ))}
            </ul>
          )}
        </section>

        <ExportJobsPanel />
      </aside>

      <section className="flex min-w-0 flex-1 flex-col">
        {!session ? (
          <div className="flex flex-1 flex-col items-center justify-center gap-3 text-muted-foreground">
            <BookOpen className="h-10 w-10 opacity-40" />
            <p className="text-sm">{t('documents.emptyState')}</p>
            <Button variant="secondary" onClick={pickDocument}>
              {t('documents.open')}
            </Button>
          </div>
        ) : (
          <>
            <header className="flex flex-col gap-3 border-b border-border py-4">
              <div className="flex items-center gap-3">
                <h1 className="min-w-0 flex-1 truncate text-lg font-semibold">{session.title}</h1>
                <Badge variant="secondary">
                  {session.language === 'mixed' ? t('documents.mixedLanguage') : session.language}
                </Badge>
                <span className="text-xs text-muted-foreground">
                  {totalSentences} {t('documents.sentences')} · {session.chunks.length}{' '}
                  {t('documents.chunks')}
                </span>
              </div>

              {memoryVerdict === 'critical' || memoryVerdict === 'warning' ? (
                <div className="flex items-center gap-2 rounded-lg border border-amber-500/40 bg-amber-500/10 px-3 py-2 text-xs text-amber-800 dark:text-amber-300">
                  <TriangleAlert className="h-4 w-4 shrink-0" />
                  <span>
                    {t('documents.memoryWarning')}
                    {memoryFreePercent !== null ? ` (${memoryFreePercent}%)` : ''}
                  </span>
                </div>
              ) : null}

              <TranslationPanel
                session={session}
                onSessionChange={setSession}
                onTargetChange={setReadingLanguage}
                onInvalidate={player.invalidate}
              />

              <div className="flex flex-wrap items-center gap-4">
                <Button
                  size="icon"
                  variant="secondary"
                  onClick={() => (player.isPlaying ? player.pause() : void player.play())}
                  disabled={player.isLoading}
                  aria-label={player.isPlaying ? t('documents.pause') : t('documents.play')}
                >
                  {player.isLoading ? (
                    <Loader2 className="h-4 w-4 animate-spin" />
                  ) : player.isPlaying ? (
                    <Pause className="h-4 w-4" />
                  ) : (
                    <Play className="h-4 w-4" />
                  )}
                </Button>

                {/* The engine fell behind the reading: say so instead of
                    leaving a silent gap between two chunks. */}
                {player.isBuffering && (
                  <span className="flex items-center gap-1.5 text-xs text-muted-foreground">
                    <Loader2 className="h-3 w-3 animate-spin" />
                    {t('documents.buffering')}
                  </span>
                )}
                {!player.isBuffering && player.isPlaying && player.headroom !== null && player.headroom < 1 && (
                  <span className="text-xs text-muted-foreground">
                    {t('documents.slowEngine', { ratio: player.headroom.toFixed(1) })}
                  </span>
                )}

                <Select
                  value={profileId ?? ''}
                  onValueChange={(value) => {
                    setProfileId(value);
                    setCustomized(true);
                  }}
                >
                  <SelectTrigger className="w-[220px]">
                    <SelectValue placeholder={t('documents.voice')} />
                  </SelectTrigger>
                  <SelectContent>
                    {readableProfiles.map((profile) => (
                      <SelectItem key={profile.id} value={profile.id}>
                        {profile.name}
                        {profile.voice_type === 'cloned' ? ` · ${t('documents.cloned')}` : ''}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>

                <div className="flex items-center gap-2">
                  <Volume2 className="h-4 w-4 text-muted-foreground" />
                  <Slider
                    value={[volume * 100]}
                    min={0}
                    max={100}
                    step={1}
                    className="w-20"
                    onValueChange={([value]) => {
                      setVolume(value / 100);
                      setCustomized(true);
                    }}
                    aria-label={t('documents.volume')}
                  />
                </div>

                <div className="flex items-center gap-2">
                  <span className="w-14 text-xs text-muted-foreground">{t('documents.rate')}</span>
                  <Slider
                    value={[rate * 100]}
                    min={RATE_MIN * 100}
                    max={RATE_MAX * 100}
                    step={RATE_STEP * 100}
                    className="w-28"
                    onValueChange={([value]) => {
                      setRate(value / 100);
                      setCustomized(true);
                    }}
                    aria-label={t('documents.rate')}
                  />
                  <span className="w-10 text-xs tabular-nums text-muted-foreground">
                    {rate.toFixed(2)}×
                  </span>
                </div>

                <div className="flex items-center gap-2">
                  <span className="w-14 text-xs text-muted-foreground">{t('documents.pitch')}</span>
                  <Slider
                    value={[pitch * 10]}
                    min={-60}
                    max={60}
                    step={1}
                    className="w-28"
                    onValueChange={([value]) => {
                      setPitch(value / 10);
                      setCustomized(true);
                    }}
                    aria-label={t('documents.pitch')}
                  />
                  <span className="w-10 text-xs tabular-nums text-muted-foreground">
                    {pitch > 0 ? '+' : ''}
                    {pitch.toFixed(1)}
                  </span>
                </div>

                <Button
                  size="sm"
                  variant="ghost"
                  onClick={openSnippetPanel}
                  disabled={activeSentence < 0}
                >
                  <Scissors className="mr-1.5 h-4 w-4" />
                  {t('documents.captureSnippet')}
                </Button>

                <ExportDocumentButton
                  docId={session.doc_id}
                  profileId={profileId}
                  pitch={pitch}
                  translation={
                    session.translation
                      ? {
                          model_name: session.translation.model_name,
                          source_language: session.translation.source_language,
                          target_language: session.translation.target_language,
                        }
                      : null
                  }
                />
              </div>
            </header>

            <div className="min-h-0 flex-1 overflow-y-auto px-2 py-4">
              <DocumentText
                sentences={session.sentences}
                activeSentence={activeSentence}
                onSelectSentence={(index) => void player.seekToSentence(index)}
                className="mx-auto max-w-[760px] text-base"
              />
            </div>

            {snippetOpen && snippetRange && (
              <div className="flex flex-col gap-3 border-t border-border py-3">
                <div className="flex items-center justify-between gap-3">
                  <p className="min-w-0 flex-1 truncate text-sm text-muted-foreground">
                    {t('documents.snippetRange')}: {snippetRange.start + 1}–{snippetRange.end + 1}
                    <span className="ml-2 tabular-nums">
                      {formatClock(snippetRange.startMs)}–{formatClock(snippetRange.endMs)}
                    </span>
                  </p>
                  <div className="flex items-center gap-1">
                    <Button
                      size="icon"
                      variant="ghost"
                      onClick={() => adjustSnippetRange({ start: -1 })}
                      aria-label={t('documents.snippetExtendStart')}
                    >
                      <ChevronLeft className="h-4 w-4" />
                    </Button>
                    <Button
                      size="icon"
                      variant="ghost"
                      onClick={() => adjustSnippetRange({ start: 1 })}
                      aria-label={t('documents.snippetShrinkStart')}
                    >
                      <ChevronRight className="h-4 w-4" />
                    </Button>
                    <Button
                      size="icon"
                      variant="ghost"
                      onClick={() => adjustSnippetRange({ end: -1 })}
                      aria-label={t('documents.snippetShrinkEnd')}
                    >
                      <ChevronLeft className="h-4 w-4 rotate-180" />
                    </Button>
                    <Button
                      size="icon"
                      variant="ghost"
                      onClick={() => adjustSnippetRange({ end: 1 })}
                      aria-label={t('documents.snippetExtendEnd')}
                    >
                      <ChevronRight className="h-4 w-4 rotate-180" />
                    </Button>
                  </div>
                  <Button size="sm" variant="ghost" onClick={() => setSnippetOpen(false)}>
                    {t('common.cancel')}
                  </Button>
                  <Button size="sm" onClick={() => void captureSnippet()}>
                    {t('documents.saveSnippet')}
                  </Button>
                </div>
                {snippetText ? (
                  <p className="max-h-28 overflow-y-auto rounded-lg bg-muted/40 px-3 py-2 text-sm text-foreground/85">
                    {snippetText}
                  </p>
                ) : null}
              </div>
            )}
          </>
        )}
      </section>

      <Dialog
        open={viewingSnippet !== null}
        onOpenChange={(open) => !open && setViewingSnippet(null)}
      >
        <DialogContent className="max-w-2xl">
          <DialogHeader>
            <DialogTitle className="truncate">{viewingSnippet?.title ?? ''}</DialogTitle>
            <DialogDescription>{t('documents.snippetFileHint')}</DialogDescription>
          </DialogHeader>
          <pre className="max-h-[60vh] overflow-auto whitespace-pre-wrap rounded-lg bg-muted/40 p-4 text-sm">
            {viewingSnippet?.content ?? ''}
          </pre>
        </DialogContent>
      </Dialog>
    </div>
  );
}
