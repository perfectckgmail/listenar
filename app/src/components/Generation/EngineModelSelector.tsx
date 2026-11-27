import { useEffect } from 'react';
import type { UseFormReturn } from 'react-hook-form';
import { ModelStatusBadge } from '@/components/ModelsTab/ModelStatusBadge';
import { FormControl } from '@/components/ui/form';
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select';
import type { VoiceProfileResponse } from '@/lib/api/types';
import { getLanguageOptionsForEngine } from '@/lib/constants/languages';
import type { GenerationFormValues } from '@/lib/hooks/useGenerationForm';
import { useModelStatusMap } from '@/lib/hooks/useModelStatus';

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
interface EngineOption {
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

const ENGINE_OPTIONS: EngineOption[] = [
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
  { value: 'tada:1B', label: 'TADA 1B', name: 'TADA', size: '1B', engine: 'tada', modelName: 'tada-1b' },
  {
    value: 'tada:3B',
    label: 'TADA 3B Multilingual',
    name: 'TADA Multilingual',
    size: '3B',
    engine: 'tada',
    modelName: 'tada-3b-ml',
  },
  { value: 'kokoro', label: 'Kokoro 82M', name: 'Kokoro', size: '82M', engine: 'kokoro', modelName: 'kokoro' },
  {
    value: 'omnivoice',
    label: 'OmniVoice (non-commercial)',
    name: 'OmniVoice (non-commercial)',
    engine: 'omnivoice',
    modelName: 'omnivoice',
  },
];

const ENGINE_DESCRIPTIONS: Record<string, string> = {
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

function getAvailableOptions(selectedProfile?: VoiceProfileResponse | null) {
  if (!selectedProfile) return ENGINE_OPTIONS;
  return ENGINE_OPTIONS.filter((opt) => isProfileCompatibleWithEngine(selectedProfile, opt.engine));
}

function getSelectValue(engine: string, modelSize?: string): string {
  if (engine === 'qwen') return `qwen:${modelSize || '1.7B'}`;
  if (engine === 'qwen_custom_voice') return `qwen_custom_voice:${modelSize || '1.7B'}`;
  if (engine === 'tada') return `tada:${modelSize || '1B'}`;
  return engine;
}

export function applyEngineSelection(form: UseFormReturn<GenerationFormValues>, value: string) {
  if (value.startsWith('qwen_custom_voice:')) {
    const [, modelSize] = value.split(':');
    form.setValue('engine', 'qwen_custom_voice');
    form.setValue('modelSize', modelSize as '1.7B' | '0.6B');
    const currentLang = form.getValues('language');
    const available = getLanguageOptionsForEngine('qwen_custom_voice');
    if (!available.some((l) => l.value === currentLang)) {
      form.setValue('language', available[0]?.value ?? 'en');
    }
  } else if (value.startsWith('qwen:')) {
    const [, modelSize] = value.split(':');
    form.setValue('engine', 'qwen');
    form.setValue('modelSize', modelSize as '1.7B' | '0.6B');
    // Validate language is supported by Qwen
    const currentLang = form.getValues('language');
    const available = getLanguageOptionsForEngine('qwen');
    if (!available.some((l) => l.value === currentLang)) {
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
      const available = getLanguageOptionsForEngine('tada');
      if (!available.some((l) => l.value === currentLang)) {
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
      const available = getLanguageOptionsForEngine(value);
      if (!available.some((l) => l.value === currentLang)) {
        form.setValue('language', available[0]?.value ?? 'en');
      }
    }
  }
}

interface EngineModelSelectorProps {
  form: UseFormReturn<GenerationFormValues>;
  compact?: boolean;
  selectedProfile?: VoiceProfileResponse | null;
}

export function EngineModelSelector({ form, compact, selectedProfile }: EngineModelSelectorProps) {
  const engine = form.watch('engine') || 'qwen';
  const modelSize = form.watch('modelSize');
  const selectValue = getSelectValue(engine, modelSize);
  const availableOptions = getAvailableOptions(selectedProfile);
  const modelStatus = useModelStatusMap();

  const currentEngineAvailable = availableOptions.some((opt) => opt.value === selectValue);

  useEffect(() => {
    if (!currentEngineAvailable && availableOptions.length > 0) {
      applyEngineSelection(form, availableOptions[0].value);
    }
  }, [availableOptions, currentEngineAvailable, form]);

  const currentOption = availableOptions.find((opt) => opt.value === selectValue);
  const currentModel = currentOption ? modelStatus.get(currentOption.modelName) : undefined;

  const itemClass = compact ? 'text-xs text-muted-foreground' : undefined;
  // The trigger clamps its value to one line, which used to cut the size off
  // the end of the name -- the one part that tells two similar models apart.
  // The name shortens on its own instead, the size keeps its own box.
  // `min-w-0` on the value keeps a long name from stretching the row.
  const triggerClass = compact
    ? 'h-8 min-w-0 text-xs bg-card border-border rounded-full hover:bg-background/50 transition-all [&>span]:line-clamp-none [&>span]:min-w-0'
    : 'min-w-0 [&>span]:line-clamp-none [&>span]:min-w-0';

  return (
    <Select value={selectValue} onValueChange={(v) => applyEngineSelection(form, v)}>
      <FormControl>
        <SelectTrigger className={triggerClass}>
          <SelectValue>
            <span className="flex w-full min-w-0 items-center gap-1">
              <span className="truncate min-w-0">{currentOption?.name ?? selectValue}</span>
              {currentOption?.size && (
                <span className="shrink-0 rounded-sm bg-muted px-0.5 text-[10px] font-medium leading-4 text-muted-foreground">
                  {currentOption.size}
                </span>
              )}
              <ModelStatusBadge model={currentModel} iconOnly className="h-4 shrink-0 px-0.5" />
            </span>
          </SelectValue>
        </SelectTrigger>
      </FormControl>
      <SelectContent side={compact ? 'top' : undefined}>
        {availableOptions.map((opt) => (
          <SelectItem
            key={opt.value}
            value={opt.value}
            className={itemClass}
            // Keep the type-ahead search on the model name; the badge text
            // would otherwise end up in the searchable text.
            textValue={opt.label}
          >
            <span className="flex items-center gap-1.5">
              <span>{opt.name}</span>
              {opt.size && (
                <span className="rounded-sm bg-muted px-1 text-[10px] font-medium leading-4 text-muted-foreground">
                  {opt.size}
                </span>
              )}
              <ModelStatusBadge model={modelStatus.get(opt.modelName)} />
            </span>
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}

/** Returns a human-readable description for the currently selected engine. */
export function getEngineDescription(engine: string): string {
  return ENGINE_DESCRIPTIONS[engine] ?? '';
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
