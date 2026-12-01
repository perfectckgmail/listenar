/** Engine capability sets shared across the generation UI and its form hook. */

import type { UseFormReturn } from 'react-hook-form';
import type { VoiceProfileResponse } from '@/lib/api/types';
import type { GenerationFormValues } from '@/lib/hooks/useGenerationForm';
import { AUTO_LANGUAGE, engineSupportsAutoLanguage, getLanguageOptionsForEngine } from './languages';

/**
 * Engines whose model actually honours the `instruct` field.
 *
 * Base Qwen3-TTS accepts the kwarg and silently ignores it, so it stays out.
 *
 * The members read the field differently: Qwen CustomVoice and Qwen
 * VoiceDesign take free-form prose ("speak in an angry tone"; VoiceDesign
 * layers it on top of the profile's stored design prompt), while OmniVoice
 * takes a closed vocabulary of attributes ("female, low pitch, british
 * accent") and raises on anything outside it.
 */
export const INSTRUCT_ENGINES: ReadonlySet<string> = new Set([
  'qwen_custom_voice',
  'qwen_voice_design',
  'omnivoice',
]);

/** Whether the given engine should show and forward the instruct field. */
export function engineSupportsInstruct(engine: string | undefined): boolean {
  return engine !== undefined && INSTRUCT_ENGINES.has(engine);
}

/**
 * Engine/model options and their display metadata.
 * Adding a new engine means adding one entry here.
 *
 * ``modelName`` is the id the backend uses in ``GET /models/status`` --
 * it is what tells us whether the weights are already on disk.
 *
 * ``name`` is the model without its size and ``size`` is the size on its own.
 * The closed trigger is narrow, so the size gets its own box: two models that
 * share a prefix ("Qwen3-TTS 0.6B" vs "Qwen3-TTS 1.7B") stay tellable apart
 * even when the name itself has to be shortened.
 */
export interface EngineOption {
  /** Value the select uses. */
  value: string;
  /** Full text -- used for type-ahead search. */
  label: string;
  /** Model name without the size. */
  name: string;
  /** Size tag, shown in its own box so it never gets cut off. */
  size?: string;
  engine: string;
  modelName: string;
}

export const ENGINE_OPTIONS: EngineOption[] = [
  {
    value: 'qwen:1.7B',
    label: 'Qwen3-TTS 1.7B',
    name: 'Qwen3-TTS',
    size: '1.7B',
    engine: 'qwen',
    modelName: 'qwen-tts-1.7B',
  },
  {
    value: 'qwen:0.6B',
    label: 'Qwen3-TTS 0.6B',
    name: 'Qwen3-TTS',
    size: '0.6B',
    engine: 'qwen',
    modelName: 'qwen-tts-0.6B',
  },
  {
    value: 'qwen_custom_voice:1.7B',
    label: 'Qwen CustomVoice 1.7B',
    name: 'Qwen CustomVoice',
    size: '1.7B',
    engine: 'qwen_custom_voice',
    modelName: 'qwen-custom-voice-1.7B',
  },
  {
    value: 'qwen_custom_voice:0.6B',
    label: 'Qwen CustomVoice 0.6B',
    name: 'Qwen CustomVoice',
    size: '0.6B',
    engine: 'qwen_custom_voice',
    modelName: 'qwen-custom-voice-0.6B',
  },
  {
    value: 'qwen_voice_design',
    label: 'Qwen VoiceDesign 1.7B',
    name: 'Qwen VoiceDesign',
    size: '1.7B',
    engine: 'qwen_voice_design',
    modelName: 'qwen-voice-design-1.7B',
  },
  { value: 'luxtts', label: 'LuxTTS', name: 'LuxTTS', engine: 'luxtts', modelName: 'luxtts' },
  {
    value: 'chatterbox',
    label: 'Chatterbox',
    name: 'Chatterbox',
    engine: 'chatterbox',
    modelName: 'chatterbox-tts',
  },
  {
    value: 'chatterbox_turbo',
    label: 'Chatterbox Turbo',
    name: 'Chatterbox Turbo',
    engine: 'chatterbox_turbo',
    modelName: 'chatterbox-turbo',
  },
  {
    value: 'tada:1B',
    label: 'TADA 1B',
    name: 'TADA',
    size: '1B',
    engine: 'tada',
    modelName: 'tada-1b',
  },
  {
    value: 'tada:3B',
    label: 'TADA 3B Multilingual',
    name: 'TADA Multilingual',
    size: '3B',
    engine: 'tada',
    modelName: 'tada-3b-ml',
  },
  {
    value: 'kokoro',
    label: 'Kokoro 82M',
    name: 'Kokoro',
    size: '82M',
    engine: 'kokoro',
    modelName: 'kokoro',
  },
  {
    value: 'omnivoice',
    label: 'OmniVoice (non-commercial)',
    name: 'OmniVoice (non-commercial)',
    engine: 'omnivoice',
    modelName: 'omnivoice',
  },
];

export const ENGINE_DESCRIPTIONS: Record<string, string> = {
  qwen: 'Multi-language, two sizes',
  qwen_custom_voice: '9 preset voices, instruct control',
  qwen_voice_design: 'Voices described in plain language',
  luxtts: 'Fast, English-focused',
  chatterbox: '23 languages, incl. Hebrew',
  chatterbox_turbo: 'English, [laugh] [cough] tags',
  tada: 'HumeAI, 700s+ coherent audio',
  kokoro: '82M params, CPU realtime, 8 langs',
  omnivoice: '23 languages, voice design. CC-BY-NC weights: non-commercial use only',
};

/** Engines that only support English and should force language to 'en' on select. */
const ENGLISH_ONLY_ENGINES = new Set(['luxtts', 'chatterbox_turbo']);

/**
 * The model sizes the generation form can hold.
 *
 * Engines that come in one size only -- Kokoro, LuxTTS and the like -- carry
 * their size in their name for the reader, but the form has no box for
 * those: it holds the size only for the engines that have more than one.
 */
export const FORM_MODEL_SIZES = ['1.7B', '0.6B', '1B', '3B'] as const;

/**
 * Whether the generation form can hold this model size.
 *
 * @param size The size the model carries, or undefined when it has none.
 *
 * @returns True when the size is one the form knows.
 */
export function isFormModelSize(
  size: string | undefined,
): size is Exclude<GenerationFormValues['modelSize'], undefined> {
  return !!size && (FORM_MODEL_SIZES as readonly string[]).includes(size);
}

/** Engines that support cloned (reference audio) profiles. */
const CLONING_ENGINES = new Set([
  'qwen',
  'luxtts',
  'chatterbox',
  'chatterbox_turbo',
  'tada',
  'omnivoice',
]);

/** Engines that synthesise a voice from a written description. */
export const DESIGN_ENGINES = new Set(['qwen_voice_design']);

/** The engine options a given voice can be read with. */
export function getAvailableOptions(selectedProfile?: VoiceProfileResponse | null): EngineOption[] {
  if (!selectedProfile) return ENGINE_OPTIONS;
  return ENGINE_OPTIONS.filter((opt) => isProfileCompatibleWithEngine(selectedProfile, opt.engine));
}

/**
 * The select value that stands for an engine and its size.
 *
 * The size that is used when the form has none is the small one: it is the
 * model that is on the disk on most machines, and the one that starts
 * fastest.
 */
export function getSelectValue(engine: string, modelSize?: string): string {
  if (engine === 'qwen') return `qwen:${modelSize || '0.6B'}`;
  if (engine === 'qwen_custom_voice') return `qwen_custom_voice:${modelSize || '0.6B'}`;
  if (engine === 'tada') return `tada:${modelSize || '1B'}`;
  return engine;
}

/**
 * Whether an engine can read a text in a given language.
 *
 * "auto" is not one of the codes an engine lists, but the engines that work
 * the language out themselves do take it -- so it counts as a fit for them.
 * Without this, picking a model for those engines would quietly drop the
 * automatic setting and pin the text to one language.
 */
function languageFitsEngine(engine: string, language: string): boolean {
  if (language === AUTO_LANGUAGE) return engineSupportsAutoLanguage(engine);
  return getLanguageOptionsForEngine(engine).some((option) => option.value === language);
}

/**
 * Apply an engine choice to the form.
 *
 * The language follows: an engine that cannot read the language the text is
 * in would read it in the wrong one, so the language falls back to one the
 * new engine supports.
 *
 * @param form The generation form.
 * @param value The select value that stands for an engine and its size.
 */
export function applyEngineSelection(form: UseFormReturn<GenerationFormValues>, value: string) {
  if (value.startsWith('qwen_custom_voice:')) {
    const [, modelSize] = value.split(':');
    form.setValue('engine', 'qwen_custom_voice');
    form.setValue('modelSize', modelSize as '1.7B' | '0.6B');
    const currentLang = form.getValues('language');
    if (!languageFitsEngine('qwen_custom_voice', currentLang)) {
      const available = getLanguageOptionsForEngine('qwen_custom_voice');
      form.setValue('language', available[0]?.value ?? 'en');
    }
  } else if (value.startsWith('qwen:')) {
    const [, modelSize] = value.split(':');
    form.setValue('engine', 'qwen');
    form.setValue('modelSize', modelSize as '1.7B' | '0.6B');
    // Validate language is supported by Qwen
    const currentLang = form.getValues('language');
    if (!languageFitsEngine('qwen', currentLang)) {
      const available = getLanguageOptionsForEngine('qwen');
      form.setValue('language', available[0]?.value ?? 'en');
    }
  } else if (value.startsWith('tada:')) {
    const [, modelSize] = value.split(':');
    form.setValue('engine', 'tada');
    form.setValue('modelSize', modelSize as '1B' | '3B');
    // TADA 1B is English-only; 3B is multilingual
    if (modelSize === '1B') {
      form.setValue('language', 'en');
    } else {
      const currentLang = form.getValues('language');
      if (!languageFitsEngine('tada', currentLang)) {
        const available = getLanguageOptionsForEngine('tada');
        form.setValue('language', available[0]?.value ?? 'en');
      }
    }
  } else {
    form.setValue('engine', value as GenerationFormValues['engine']);
    form.setValue('modelSize', undefined as unknown as '1.7B' | '0.6B');
    if (ENGLISH_ONLY_ENGINES.has(value)) {
      form.setValue('language', 'en');
    } else {
      // If current language isn't supported by the new engine, reset to first available
      const currentLang = form.getValues('language');
      if (!languageFitsEngine(value, currentLang)) {
        const available = getLanguageOptionsForEngine(value);
        form.setValue('language', available[0]?.value ?? 'en');
      }
    }
  }
}

/**
 * Check if a profile is compatible with the currently selected engine.
 * Useful for UI hints.
 */
export function isProfileCompatibleWithEngine(
  profile: VoiceProfileResponse,
  engine: string,
): boolean {
  const voiceType = profile.voice_type || 'cloned';
  if (voiceType === 'preset') return profile.preset_engine === engine;
  if (voiceType === 'cloned') return CLONING_ENGINES.has(engine);
  if (voiceType === 'designed') return DESIGN_ENGINES.has(engine);
  return true;
}
