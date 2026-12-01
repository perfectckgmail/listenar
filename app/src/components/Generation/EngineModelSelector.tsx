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
import {
  applyEngineSelection,
  ENGINE_DESCRIPTIONS,
  getAvailableOptions,
  getSelectValue,
} from '@/lib/constants/engines';
import type { GenerationFormValues } from '@/lib/hooks/useGenerationForm';
import { useModelStatusMap } from '@/lib/hooks/useModelStatus';

interface EngineModelSelectorProps {
  form: UseFormReturn<GenerationFormValues>;
  compact?: boolean;
  selectedProfile?: VoiceProfileResponse | null;
  /** Called when the reader picks a model by hand. */
  onEngineChange?: (value: string) => void;
}

export function EngineModelSelector({
  form,
  compact,
  selectedProfile,
  onEngineChange,
}: EngineModelSelectorProps) {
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
    <Select
      value={selectValue}
      onValueChange={(v) => {
        applyEngineSelection(form, v);
        onEngineChange?.(v);
      }}
    >
      <FormControl>
        <SelectTrigger className={triggerClass}>
          <SelectValue>
            <span className="flex w-full min-w-0 items-center gap-1">
              <span className="truncate min-w-0">{currentOption?.name ?? selectValue}</span>
              {currentOption?.size && (
                <span className="shrink-0 rounded-sm bg-muted px-0.5 text-xs font-medium leading-4 text-muted-foreground">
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
                <span className="rounded-sm bg-muted px-1 text-xs font-medium leading-4 text-muted-foreground">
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
