import type * as React from 'react';
import { cn } from '@/lib/utils/cn';

export type TooltipSide = 'right' | 'left' | 'top' | 'bottom';

export interface TooltipProps {
  /** The hint shown next to the control. */
  label: React.ReactNode;
  /** Where the hint sits relative to the control. */
  side?: TooltipSide;
  className?: string;
  children: React.ReactNode;
}

const SIDE_POSITION: Record<TooltipSide, string> = {
  right: 'left-full top-1/2 ml-2 -translate-y-1/2',
  left: 'right-full top-1/2 mr-2 -translate-y-1/2',
  top: 'bottom-full left-1/2 mb-2 -translate-x-1/2',
  bottom: 'left-1/2 top-full mt-2 -translate-x-1/2',
};

/**
 * A small hover hint for controls that show nothing but an icon.
 *
 * The app ships without a tooltip library and the only place that needs one
 * is the icon-only sidebar, so this stays a plain CSS tooltip: it appears
 * after a short delay, never covers the control, and never swallows clicks.
 */
export function Tooltip({ label, side = 'right', className, children }: TooltipProps) {
  return (
    <span className={cn('group/tt relative inline-flex', className)}>
      {children}
      <span
        role="tooltip"
        className={cn(
          'pointer-events-none absolute z-50 whitespace-nowrap rounded-md bg-foreground px-2 py-1 text-xs font-medium text-background opacity-0 shadow-md transition-opacity delay-300 duration-150',
          'group-hover/tt:opacity-100',
          SIDE_POSITION[side],
        )}
      >
        {label}
      </span>
    </span>
  );
}
