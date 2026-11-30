import { useEffect, useMemo, useRef } from 'react';
import type { DocumentSentence } from '@/lib/api/types';
import { cn } from '@/lib/utils/cn';

interface DocumentTextProps {
  sentences: DocumentSentence[];
  activeSentence: number;
  onSelectSentence: (index: number) => void;
  className?: string;
}

interface Paragraph {
  kind: string;
  level: number;
  sentences: DocumentSentence[];
}

const HEADING_CLASS: Record<number, string> = {
  1: 'text-2xl font-semibold mt-8 mb-3',
  2: 'text-xl font-semibold mt-7 mb-2.5',
  3: 'text-lg font-semibold mt-6 mb-2',
  4: 'text-base font-semibold mt-5 mb-2',
  5: 'text-base font-semibold mt-4 mb-1.5',
  6: 'text-sm font-semibold mt-4 mb-1.5',
};

/**
 * The document as the reader sees it.
 *
 * Every sentence is its own clickable span so the highlight can move
 * exactly where the voice is, and so a click can jump the reading to that
 * sentence.  Headings, list items and quotations keep the shape they had in
 * the source file.
 */
export function DocumentText({
  sentences,
  activeSentence,
  onSelectSentence,
  className,
}: DocumentTextProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const activeRef = useRef<HTMLButtonElement | null>(null);

  const paragraphs = useMemo<Paragraph[]>(() => {
    const groups: Paragraph[] = [];
    for (const sentence of sentences) {
      const last = groups[groups.length - 1];
      if (last && last.kind === sentence.kind && last.level === sentence.level) {
        last.sentences.push(sentence);
        continue;
      }
      groups.push({ kind: sentence.kind, level: sentence.level, sentences: [sentence] });
    }
    return groups;
  }, [sentences]);

  useEffect(() => {
    if (activeSentence < 0) return;
    const node = activeRef.current;
    if (!node) return;
    node.scrollIntoView({ behavior: 'smooth', block: 'center' });
  }, [activeSentence]);

  return (
    <div ref={containerRef} className={cn('select-none', className)}>
      {paragraphs.map((paragraph) => {
        const key = paragraph.sentences[0].index;
        const body = paragraph.sentences.map((sentence) => (
          <button
            key={sentence.index}
            type="button"
            ref={sentence.index === activeSentence ? activeRef : undefined}
            data-sentence-index={sentence.index}
            onClick={() => onSelectSentence(sentence.index)}
            className={cn(
              'inline rounded-[3px] border-0 bg-transparent p-0 font-inherit text-inherit align-baseline cursor-pointer transition-colors duration-150',
              sentence.index === activeSentence
                ? 'bg-accent/25 text-foreground shadow-[inset_0_0_0_1px_hsl(var(--accent)/0.35)]'
                : 'hover:bg-foreground/[0.06]',
            )}
          >
            {sentence.translation ? (
              <>
                {sentence.translation}
                <span className="ml-1.5 text-[0.8em] text-muted-foreground/70">
                  {sentence.display_text}
                </span>
              </>
            ) : (
              sentence.display_text
            )}
          </button>
        ));

        if (paragraph.kind === 'heading') {
          const size = HEADING_CLASS[paragraph.level] ?? HEADING_CLASS[6];
          return (
            <h2 key={key} className={cn(size, 'text-foreground/90 leading-snug')}>
              {body}
            </h2>
          );
        }

        if (paragraph.kind === 'list_item') {
          return (
            <div key={key} className="flex gap-2.5 pl-1 my-1.5">
              <span className="text-muted-foreground/60 select-none leading-relaxed">•</span>
              <p className="leading-relaxed text-foreground/85">{body}</p>
            </div>
          );
        }

        if (paragraph.kind === 'quote') {
          return (
            <blockquote
              key={key}
              className="border-l-2 border-accent/40 pl-4 my-3 text-foreground/75 italic leading-relaxed"
            >
              {body}
            </blockquote>
          );
        }

        return (
          <p key={key} className="leading-[1.9] text-foreground/85 my-3">
            {body}
          </p>
        );
      })}
    </div>
  );
}
