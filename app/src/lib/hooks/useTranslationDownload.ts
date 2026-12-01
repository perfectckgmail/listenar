import { useQueryClient } from '@tanstack/react-query';
import { useCallback, useRef, useState } from 'react';
import { apiClient } from '@/lib/api/client';
import type { TranslationModelInfo } from '@/lib/api/types';
import { useModelDownloadToast } from '@/lib/hooks/useModelDownloadToast';

/** A model that is missing, and the work that waits for it. */
export interface PendingTranslation {
  model: TranslationModelInfo;
  run: () => Promise<boolean>;
}

/**
 * Makes sure a translation model is on disk before the work starts.
 *
 * The app never fetches a model behind the user's back: when the chosen
 * model is missing, the caller is asked first, and the work only starts
 * once the download has finished.
 */
export function useTranslationDownload() {
  const queryClient = useQueryClient();
  const [pending, setPending] = useState<PendingTranslation | null>(null);
  const [downloading, setDownloading] = useState<TranslationModelInfo | null>(null);
  const pendingRef = useRef<PendingTranslation | null>(null);
  // The caller waits for the work to finish, so the answer has to find its
  // way back to whoever asked for it.
  const resolverRef = useRef<((done: boolean) => void) | null>(null);

  const handleComplete = useCallback(async () => {
    setDownloading(null);
    void queryClient.invalidateQueries({ queryKey: ['translationModels'] });
    const next = pendingRef.current;
    const resolve = resolverRef.current;
    pendingRef.current = null;
    resolverRef.current = null;
    setPending(null);
    if (!next) {
      resolve?.(false);
      return;
    }
    resolve?.(await next.run());
  }, [queryClient]);

  const handleError = useCallback(() => {
    setDownloading(null);
    pendingRef.current = null;
    resolverRef.current?.(false);
    resolverRef.current = null;
    setPending(null);
  }, []);

  useModelDownloadToast({
    modelName: downloading?.model_name ?? '',
    displayName: downloading?.display_name ?? '',
    enabled: !!downloading,
    onComplete: handleComplete,
    onError: handleError,
  });

  /**
   * Run the work now, or ask about the missing model first.
   *
   * @param model The model the work needs.
   * @param run The work itself. It says whether it went through.
   *
   * @returns Whether the work went through. When the model has to be
   *   fetched first, the answer comes once the download is done.
   */
  const ensure = useCallback(
    (model: TranslationModelInfo | null | undefined, run: () => Promise<boolean>) => {
      if (!model) return Promise.resolve(false);
      if (model.downloaded) return run();
      const entry: PendingTranslation = { model, run };
      pendingRef.current = entry;
      setPending(entry);
      return new Promise<boolean>((resolve) => {
        resolverRef.current = resolve;
      });
    },
    [],
  );

  /** Start the download the user confirmed. */
  const confirm = useCallback(async () => {
    const entry = pendingRef.current;
    if (!entry) return;
    pendingRef.current = null;
    setPending(null);
    setDownloading(entry.model);
    try {
      await apiClient.triggerModelDownload(entry.model.model_name);
    } catch {
      setDownloading(null);
    }
  }, []);

  /** Go back to what the user was doing before the prompt. */
  const cancel = useCallback(() => {
    pendingRef.current = null;
    resolverRef.current?.(false);
    resolverRef.current = null;
    setPending(null);
  }, []);

  return { pending, downloading, ensure, confirm, cancel };
}
