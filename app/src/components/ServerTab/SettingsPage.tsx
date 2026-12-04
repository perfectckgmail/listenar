import type { ReactNode } from 'react';

/**
 * The frame every settings page sits in.
 *
 * The reading column keeps a comfortable measure on purpose: a line of
 * setting text is easier to scan when it is not stretched across the whole
 * window.  The space beside it is not a void — it carries what belongs to
 * the side (notes, quick links, an index), so the page reads as one object
 * instead of a narrow strip floating in an empty pane.
 */
export function SettingsPage({ children, aside }: { children: ReactNode; aside?: ReactNode }) {
  return (
    <div className="flex max-w-5xl items-start gap-8">
      <div className="min-w-0 max-w-2xl flex-1">{children}</div>
      {aside ? (
        <aside className="hidden w-[280px] shrink-0 space-y-6 lg:block sticky top-0">{aside}</aside>
      ) : null}
    </div>
  );
}

/**
 * A small panel for the side column.
 */
export function SideCard({ title, children }: { title?: string; children: ReactNode }) {
  return (
    <div className="rounded-lg border border-border/60 p-4">
      {title ? <h3 className="mb-2 text-sm font-semibold">{title}</h3> : null}
      {children}
    </div>
  );
}

/**
 * A label and its value on one line, for the side column.
 */
export function SideFact({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-baseline justify-between gap-3">
      <dt className="text-muted-foreground">{label}</dt>
      <dd className="min-w-0 truncate text-right font-medium">{value}</dd>
    </div>
  );
}
