import { create } from 'zustand';
import { AUTO_LANGUAGE } from '@/lib/constants/languages';

/**
 * What the reader wrote but has not read out loud yet.
 *
 * The generation box is part of the page, so it is built again from scratch
 * every time the reader walks to another part of the app and comes back.
 * This store keeps the wording in between: the text is still there, the
 * language is still the one that was chosen, and a translation that was made
 * is still in place.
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
  /** The engine that reads it. */
  engine?: string;
  /** The size of the model, for the engines that have more than one. */
  modelSize?: string;
  /** The stage direction, for the engines that take one. */
  instruct: string;
  /** Whether the text is rewritten in the voice's own character. */
  personality: boolean;
  /** The effects preset that is applied. */
  presetId: string | null;
  /** The language the text was translated into; null while it is the original. */
  translatedLanguage: string | null;
  /** The language the text was written in before it was translated. */
  translatedFrom: string | null;
  /** The wording before the translation, so it can be put back. */
  originalText: string | null;
  /** The language pair and the model the translation uses. */
  translation: {
    /** "auto" means the language is worked out from the text itself. */
    sourceLanguage: string;
    targetLanguage: string;
    modelName: string;
  };
  /** Whether the reader picked the translation model by hand. */
  translationModelPicked: boolean;
  /** Whether the reader picked the target language by hand. */
  translationTargetPicked: boolean;
}

const EMPTY_DRAFT: GenerationDraft = {
  text: '',
  language: AUTO_LANGUAGE,
  instruct: '',
  personality: false,
  presetId: null,
  translatedLanguage: null,
  translatedFrom: null,
  originalText: null,
  translation: {
    sourceLanguage: 'auto',
    targetLanguage: 'zh',
    modelName: '',
  },
  translationModelPicked: false,
  translationTargetPicked: false,
};

interface GenerationDraftStore {
  draft: GenerationDraft;
  /** Change parts of the draft. */
  setDraft: (patch: Partial<GenerationDraft>) => void;
  /** Change the language pair or the model of the translation. */
  setTranslation: (patch: Partial<GenerationDraft['translation']>) => void;
  /** Throw the draft away -- the text was read out loud. */
  clearDraft: () => void;
}

export const useGenerationDraftStore = create<GenerationDraftStore>((set) => ({
  draft: EMPTY_DRAFT,

  setDraft: (patch) => set((state) => ({ draft: { ...state.draft, ...patch } })),

  setTranslation: (patch) =>
    set((state) => ({
      draft: { ...state.draft, translation: { ...state.draft.translation, ...patch } },
    })),

  clearDraft: () => set({ draft: EMPTY_DRAFT }),
}));
