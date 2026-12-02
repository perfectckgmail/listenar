import { source } from '@/lib/source';
import { createCjkTokenizer } from '@/lib/search-tokenizer';
import { createFromSource } from 'fumadocs-core/search/server';

export const { GET } = createFromSource(source, {
  // Orama's built-in language splitters all strip CJK characters, which
  // would leave this Chinese documentation site with an empty search index.
  tokenizer: createCjkTokenizer(),
});
