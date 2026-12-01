import { create } from 'zustand';
import { AUTO_LANGUAGE } from '@/lib/constants/languages';

/**
 * What the reader wrote but has not read out loud yet.
 *
 * The generation box is part of the page, so it is built again from scratch
 * every time the reader walks to another part of the app and comes back.
 * This store keeps the wording in between: the text is still there, and a
 * translation that was made is still in place.
 *
 * The choices -- the model, the language, the effect -- are not here: they
 * are settings rather than a half-finished thought, so they live in the
 * preferences store and follow the reader from one day to the next.
 *
 * The store lives for the session only.  The wording is not written to disk:
 * it is a half-finished thought, not something that should follow the reader
 * to the next day.
 */
export interface GenerationDraft {
  /** The text in the box. */
  text: string;
  /** The language the text is read in. */
  language: string;
  /** The language the text was translated into; null while it is the original. */
  translatedLanguage: string | null;
  /** The language the text was written in before it was translated. */
  translatedFrom: string | null;
  /** The wording before the translation, so it can be put back. */
  originalText: string | null;
  /** Whether the reader picked the translation model by hand. */
  translationModelPicked: boolean;
  /** Whether the reader picked the target language by hand. */
  translationTargetPicked: boolean;
  /** Whether the reader picked the source language by hand. */
  translationSourcePicked: boolean;
}

const EMPTY_DRAFT: GenerationDraft = {
  text: '',
  language: AUTO_LANGUAGE,
  translatedLanguage: null,
  translatedFrom: null,
  originalText: null,
  translationModelPicked: false,
  translationTargetPicked: false,
  translationSourcePicked: false,
};

interface GenerationDraftStore {
  draft: GenerationDraft;
  /** Change parts of the draft. */
  setDraft: (patch: Partial<GenerationDraft>) => void;
  /** Throw the draft away -- the text was read out loud. */
  clearDraft: () => void;
}

export const useGenerationDraftStore = create<GenerationDraftStore>((set) => ({
  draft: EMPTY_DRAFT,

  setDraft: (patch) => set((state) => ({ draft: { ...state.draft, ...patch } })),

  clearDraft: () => set({ draft: EMPTY_DRAFT }),
}));
