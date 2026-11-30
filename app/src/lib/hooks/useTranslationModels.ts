import { useQuery } from '@tanstack/react-query';
import { apiClient } from '@/lib/api/client';

/**
 * The models that can translate, narrowed to one language pair.
 *
 * The pair is what makes the list short: a document that will be read in
 * Chinese only needs a model that can produce Chinese, so the reader shows
 * that model plus the multilingual one -- not the whole catalogue.
 */
export function useTranslationModels(
  sourceLanguage?: string | null,
  targetLanguage?: string | null,
) {
  const query = useQuery({
    queryKey: ['translationModels', sourceLanguage ?? '', targetLanguage ?? ''],
    queryFn: () => apiClient.getTranslationModels(sourceLanguage, targetLanguage),
    staleTime: 30_000,
  });

  return {
    models: query.data?.models ?? [],
    pairs: query.data?.pairs ?? [],
    isLoading: query.isLoading,
    isFetching: query.isFetching,
    refetch: query.refetch,
  };
}
