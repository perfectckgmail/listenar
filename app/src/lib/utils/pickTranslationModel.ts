import type { TranslationModelInfo } from '@/lib/api/types';

/**
 * The model that suits a language pair best.
 *
 * The order is deliberate:
 *
 * 1. a model that is **already on disk** -- nothing has to be fetched, so the
 *    translation can start right away;
 * 2. among those, the one **built for exactly this pair** (a Marian
 *    checkpoint): it is small and it runs on the CPU;
 * 3. the multilingual model, which reads any pair -- the fallback when the
 *    pair has no small model of its own;
 * 4. only when nothing is on disk yet: the exact-pair model first, because
 *    it is the smaller download, and the multilingual one after it.
 *
 * A model that cannot do the pair is never picked: a single-pair checkpoint
 * needs its own source language named, and the multilingual one is the only
 * one that can work it out on its own.
 *
 * @param models The models the backend offers for the pair.
 * @param sourceLanguage The language the text is written in, or null when it
 *   could not be worked out.
 * @param targetLanguage The language the text is to be read in.
 *
 * @returns The model to use, or null when none of them fits.
 */
export function pickTranslationModel(
  models: TranslationModelInfo[],
  sourceLanguage: string | null,
  targetLanguage: string,
): TranslationModelInfo | null {
  const usable = models.filter((model) => canTranslateModel(model, sourceLanguage, targetLanguage));
  if (!usable.length) return null;

  const buckets: TranslationModelInfo[][] = [
    usable.filter((model) => model.downloaded && isExactPair(model)),
    usable.filter((model) => model.downloaded && !isExactPair(model)),
    usable.filter((model) => !model.downloaded && isExactPair(model)),
    usable.filter((model) => !model.downloaded && !isExactPair(model)),
  ];

  for (const bucket of buckets) {
    if (!bucket.length) continue;
    // The smallest one goes first: it starts the fastest and needs the least
    // disk when it does have to be fetched.
    return [...bucket].sort(bySize)[0];
  }

  return null;
}

/** Whether a model can translate the given pair at all. */
export function canTranslateModel(
  model: TranslationModelInfo,
  sourceLanguage: string | null,
  targetLanguage: string,
): boolean {
  if (model.target_language && model.target_language !== targetLanguage) return false;
  if (isExactPair(model)) {
    // A single-pair model only works when the source is named and matches.
    return sourceLanguage !== null && model.source_language === sourceLanguage;
  }
  return true;
}

/** Whether the model is the small checkpoint built for exactly this pair. */
function isExactPair(model: TranslationModelInfo): boolean {
  return model.family === 'marian' && !!model.source_language && !!model.target_language;
}

/** The smaller model comes first; a model without a size comes last. */
function bySize(a: TranslationModelInfo, b: TranslationModelInfo): number {
  const sizeA = Number.parseFloat(a.model_size ?? '');
  const sizeB = Number.parseFloat(b.model_size ?? '');
  if (Number.isNaN(sizeA)) return 1;
  if (Number.isNaN(sizeB)) return -1;
  return sizeA - sizeB;
}
