import changelogRaw from 'virtual:changelog';
import { useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { type ChangelogEntry, parseChangelog } from '@/lib/utils/parseChangelog';
import { SideCard, SettingsPage } from './SettingsPage';

function renderMarkdown(md: string): React.ReactNode[] {
  const lines = md.split('\n');
  const elements: React.ReactNode[] = [];
  let i = 0;

  while (i < lines.length) {
    const line = lines[i];

    // Skip empty lines
    if (line.trim() === '') {
      i++;
      continue;
    }

    // Tables — collect all lines starting with |
    if (line.trim().startsWith('|')) {
      const tableLines: string[] = [];
      while (i < lines.length && lines[i].trim().startsWith('|')) {
        tableLines.push(lines[i]);
        i++;
      }
      elements.push(renderTable(tableLines, elements.length));
      continue;
    }

    // Headings
    if (line.startsWith('#### ')) {
      elements.push(
        <h5 key={elements.length} className="text-sm font-medium mt-5 mb-1">
          {inlineMarkdown(line.slice(5))}
        </h5>,
      );
      i++;
      continue;
    }
    if (line.startsWith('### ')) {
      elements.push(
        <h4 key={elements.length} className="text-sm font-medium mt-6 mb-2">
          {inlineMarkdown(line.slice(4))}
        </h4>,
      );
      i++;
      continue;
    }

    // List items — collect consecutive
    if (line.startsWith('- ')) {
      const items: string[] = [];
      while (i < lines.length && lines[i].startsWith('- ')) {
        items.push(lines[i].slice(2));
        i++;
      }
      elements.push(
        <ul key={elements.length} className="space-y-1 my-2">
          {items.map((item, idx) => (
            <li key={idx} className="text-sm text-muted-foreground flex gap-2">
              <span className="text-muted-foreground/50 select-none shrink-0">&bull;</span>
              <span>{inlineMarkdown(item)}</span>
            </li>
          ))}
        </ul>,
      );
      continue;
    }

    // Paragraph
    elements.push(
      <p key={elements.length} className="text-sm text-muted-foreground my-2">
        {inlineMarkdown(line)}
      </p>,
    );
    i++;
  }

  return elements;
}

function renderTable(tableLines: string[], keyBase: number): React.ReactNode {
  const parseRow = (line: string) =>
    line
      .split('|')
      .slice(1, -1)
      .map((c) => c.trim());

  const headers = parseRow(tableLines[0]);
  // Skip separator line (index 1)
  const rows = tableLines.slice(2).map(parseRow);

  return (
    <div key={keyBase} className="overflow-x-auto my-3">
      <table className="text-sm w-full">
        <thead>
          <tr className="border-b">
            {headers.map((h, hIdx) => (
              <th
                key={hIdx}
                className="text-left py-1.5 pr-4 text-muted-foreground font-medium text-xs"
              >
                {inlineMarkdown(h)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, rowIdx) => (
            <tr key={rowIdx} className="border-b border-border/50">
              {row.map((cell, cellIdx) => (
                <td key={cellIdx} className="py-1.5 pr-4 text-muted-foreground">
                  {inlineMarkdown(cell)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function inlineMarkdown(text: string): React.ReactNode {
  // Process inline markdown: bold, code, links
  const parts: React.ReactNode[] = [];
  // Regex matches: **bold**, `code`, [text](url)
  const inlineRe = /\*\*(.+?)\*\*|`([^`]+)`|\[([^\]]+)\]\(([^)]+)\)/g;
  let lastIndex = 0;
  let match: RegExpExecArray | null = inlineRe.exec(text);

  while (match !== null) {
    if (match.index > lastIndex) {
      parts.push(text.slice(lastIndex, match.index));
    }

    if (match[1] !== undefined) {
      // Bold
      parts.push(
        <strong key={parts.length} className="font-medium text-foreground">
          {match[1]}
        </strong>,
      );
    } else if (match[2] !== undefined) {
      // Code
      parts.push(
        <code key={parts.length} className="px-1 py-0.5 rounded bg-muted text-xs font-mono">
          {match[2]}
        </code>,
      );
    } else if (match[3] !== undefined && match[4] !== undefined) {
      // Link
      parts.push(
        <a
          key={parts.length}
          href={match[4]}
          target="_blank"
          rel="noopener noreferrer"
          className="text-accent hover:underline"
        >
          {match[3]}
        </a>,
      );
    }

    lastIndex = match.index + match[0].length;
    match = inlineRe.exec(text);
  }

  if (lastIndex < text.length) {
    parts.push(text.slice(lastIndex));
  }

  return parts.length === 1 ? parts[0] : parts;
}

function ChangelogEntryCard({ entry, anchorId }: { entry: ChangelogEntry; anchorId: string }) {
  const { t } = useTranslation();
  const [expanded, setExpanded] = useState(false);
  const content = useMemo(() => renderMarkdown(entry.body), [entry.body]);
  // The upstream history is gone, so an entry is short enough to read in one
  // go -- only fold away something genuinely long.
  const isLong = entry.body.split('\n').length > 40;

  return (
    <div id={anchorId} className="scroll-mt-6 border-b border-border/50 pb-6">
      <div className="flex items-baseline gap-3 mb-3">
        <h3 className="text-xl font-semibold tracking-tight">
          {entry.version === 'Unreleased' ? t('settings.changelog.devBadge') : entry.version}
        </h3>
        {entry.date && <span className="text-xs text-muted-foreground">{entry.date}</span>}
      </div>

      <div className={isLong && !expanded ? 'max-h-48 overflow-hidden relative' : ''}>
        {content}
        {isLong && !expanded && (
          <div className="absolute bottom-0 left-0 right-0 h-16 bg-gradient-to-t from-background to-transparent" />
        )}
      </div>

      {isLong && (
        <button
          onClick={() => setExpanded(!expanded)}
          className="text-xs text-accent hover:underline mt-2"
        >
          {expanded ? t('settings.changelog.showLess') : t('settings.changelog.showMore')}
        </button>
      )}
    </div>
  );
}

export function ChangelogPage() {
  const { t } = useTranslation();
  const entries = useMemo(() => parseChangelog(changelogRaw), []);

  const anchorFor = (entry: ChangelogEntry) =>
    `changelog-${entry.version.toLowerCase().replace(/[^a-z0-9]+/g, '-')}`;

  return (
    <SettingsPage
      aside={
        <SideCard title={t('settings.changelog.aside.title')}>
          <nav className="-mx-1 space-y-0.5">
            {entries.map((entry) => (
              <button
                key={entry.version}
                type="button"
                onClick={() =>
                  document
                    .getElementById(anchorFor(entry))
                    ?.scrollIntoView({ behavior: 'smooth', block: 'start' })
                }
                className="flex w-full items-baseline justify-between gap-2 rounded-md px-1.5 py-1.5 text-left transition-colors hover:bg-muted/60"
              >
                <span className="text-sm font-medium">
                  {entry.version === 'Unreleased' ? t('settings.changelog.devBadge') : entry.version}
                </span>
                {entry.date && (
                  <span className="shrink-0 text-xs text-muted-foreground">{entry.date}</span>
                )}
              </button>
            ))}
          </nav>
        </SideCard>
      }
    >
      <div className="space-y-6">
        {entries.map((entry) => (
          <ChangelogEntryCard key={entry.version} entry={entry} anchorId={anchorFor(entry)} />
        ))}
      </div>
    </SettingsPage>
  );
}
