import { create } from 'zustand';
import { persist } from 'zustand/middleware';
import { AUTO_LANGUAGE } from '@/lib/constants/languages';

/**
 * The choices the reader made last time.
 *
 * A model, a language, an effect or a translation pair is picked once and
 * then used again and again -- changing it is deliberate, and nobody wants to
 * pick the same engine every morning.  The store keeps the last choice of
 * each of them and puts it back the next time the box is opened.
 *
 * Unlike the draft, this does follow the reader from one day to the next:
 * these are settings, not a half-finished thought.
 */
export interface Preferences {
  /** The engine that reads the text. */
  engine: string;
  /** The size of the model, for the engines that have more than one. */
  modelSize: string;
  /**
   * Whether the reader picked the model by hand.
   *
   * A model that was picked on purpose is not swapped for another one
   * behind the reader's back -- not even when it is not on the disk: then
   * the reader is asked whether to fetch it.
   */
  modelChosen: boolean;
  /** The language the text is read in. */
  language: string;
  /** The effects preset that is applied. */
  effectPresetId: string | null;
  /** Whether the text is rewritten in the voice's own character. */
  personality: boolean;
  /** The stage direction, for the engines that take one. */
  instruct: string;
  /** The language the text is written in before it is translated. */
  translationSourceLanguage: string;
  /** The language the text is translated into. */
  translationTargetLanguage: string;
  /** The model the translation uses. */
  translationModelName: string;
  /**
   * Whether the reader picked the target language by hand.
   *
   * A target that was chosen on purpose is not moved to the other language
   * again, not even the next day.
   */
  translationTargetChosen: boolean;
  /** Whether the reader picked the translation model by hand. */
  translationModelChosen: boolean;
}

const DEFAULT_PREFERENCES: Preferences = {
  engine: 'qwen',
  modelSize: '0.6B',
  language: AUTO_LANGUAGE,
  effectPresetId: null,
  personality: false,
  instruct: '',
  translationSourceLanguage: 'auto',
  translationTargetLanguage: 'zh',
  translationModelName: '',
  translationTargetChosen: false,
  translationModelChosen: false,
  modelChosen: false,
};

interface PreferencesStore {
  preferences: Preferences;
  /** Change parts of the remembered choices. */
  setPreferences: (patch: Partial<Preferences>) => void;
}

export const usePreferencesStore = create<PreferencesStore>()(
  persist(
    (set) => ({
      preferences: DEFAULT_PREFERENCES,

      setPreferences: (patch) =>
        set((state) => ({ preferences: { ...state.preferences, ...patch } })),
    }),
    {
      name: 'listenar-preferences',
    },
  ),
);
