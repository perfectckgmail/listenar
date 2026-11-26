import { useQuery } from '@tanstack/react-query';
import { useMemo } from 'react';
import { apiClient } from '@/lib/api/client';
import type { ModelStatus } from '@/lib/api/types';

/**
 * Shared query key for the model cache state.
 *
 * The model management page already polls this every 5 s. Reusing the same
 * key means the engine picker and the model page share one request instead
 * of each running their own poll.
 */
export const MODEL_STATUS_QUERY_KEY = ['modelStatus'] as const;

/**
 * The cache state of every known model.
 *
 * Polls while mounted so a download that finishes elsewhere shows up on its
 * own; a query that is already mounted elsewhere is deduplicated by react
 * query rather than polled twice.
 */
export function useModelStatus() {
  return useQuery({
    queryKey: MODEL_STATUS_QUERY_KEY,
    queryFn: () => apiClient.getModelStatus(),
    refetchInterval: 5000,
  });
}

/**
 * Model cache state keyed by ``model_name``.
 *
 * A missing entry means "not in the registry yet" and callers should treat
 * it as "not downloaded" -- the first request may simply still be in flight.
 */
export function useModelStatusMap(): Map<string, ModelStatus> {
  const { data } = useModelStatus();

  return useMemo(() => {
    const map = new Map<string, ModelStatus>();
    for (const model of data?.models ?? []) {
      map.set(model.model_name, model);
    }
    return map;
  }, [data]);
}
