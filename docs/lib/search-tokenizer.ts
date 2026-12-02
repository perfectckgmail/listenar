import { components } from '@orama/orama';

type DefaultTokenizer = ReturnType<typeof components.tokenizer.createTokenizer>;

/** Runs of Han, Kana and Hangul characters. */
const CJK_RUN = /[\u3400-\u4DBF\u4E00-\u9FFF\uF900-\uFAFF\u3040-\u30FF\uAC00-\uD7AF]+/g;

/**
 * Orama ships one splitter per supported language, and every one of them
 * drops CJK characters — the `english` splitter keeps only Latin letters,
 * which would leave the Chinese docs with an empty search index.
 *
 * This tokenizer keeps the default Latin behaviour and additionally indexes
 * CJK runs as single characters plus character bigrams, which is what
 * Chinese search needs to match a word inside a sentence.
 */
export function createCjkTokenizer(): DefaultTokenizer {
  const tokenizer = components.tokenizer.createTokenizer({ language: 'english' });
  const baseTokenize = tokenizer.tokenize;

  tokenizer.tokenize = function tokenize(
    this: DefaultTokenizer,
    input: string,
    language?: string,
    prop?: string,
    withCache = true,
  ): string[] {
    if (typeof input !== 'string') return baseTokenize(input, language, prop, withCache);
    if (prop && this.tokenizeSkipProperties.has(prop)) {
      return baseTokenize(input, language, prop, withCache);
    }

    const cjkTokens: string[] = [];
    const withoutCjk = input.replace(CJK_RUN, (run) => {
      for (let index = 0; index < run.length; index += 1) {
        cjkTokens.push(run[index]);
        if (index + 1 < run.length) cjkTokens.push(run.slice(index, index + 2));
      }
      return ' ';
    });

    const tokens = baseTokenize(withoutCjk, language, prop, withCache);
    const normalize = this.normalizeToken.bind(this, prop ?? '');
    for (const token of cjkTokens) {
      const normalized = normalize(token, withCache);
      if (normalized) tokens.push(normalized);
    }

    return this.allowDuplicates ? tokens : Array.from(new Set(tokens));
  };

  return tokenizer;
}
