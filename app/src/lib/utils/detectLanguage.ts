/**
 * Guessing which language a text is written in.
 *
 * The reader picks the language it wants to hear; this is the other side of
 * it -- what the text already is.  The guess decides which translation model
 * is worth offering: a model that knows one pair is small and fast, but only
 * right when the pair is right.
 *
 * The guess is deliberately shy.  A text whose language cannot be told apart
 * with confidence is reported as unknown, and the caller then lets the
 * multilingual model work it out -- that model reads any language, so a
 * wrong guess cannot make it produce nonsense.
 */

/** Words that only English has, used to tell English from other Latin scripts. */
const ENGLISH_MARKERS = new Set([
  'the',
  'and',
  'that',
  'with',
  'you',
  'this',
  'are',
  'was',
  'were',
  'have',
  'they',
  'from',
  'would',
  'about',
  'which',
  'their',
  'there',
  'these',
  'other',
  'been',
  'than',
  'then',
  'them',
  'into',
  'more',
  'some',
  'such',
  'only',
  'also',
  'just',
  'like',
  'will',
  'hello',
  'hi',
  'okay',
  'thanks',
  'please',
  'welcome',
  'reader',
  'document',
  'voice',
  'speech',
  'machine',
  'sentence',
  'translation',
  'aloud',
  'opens',
  'reads',
  'runs',
  'thing',
  'whole',
  'every',
  'text',
  'your',
  'what',
  'when',
  'where',
  'yourself',
  'cannot',
  'because',
  'should',
  'could',
]);

/** How much of the text has to be English before it is called English. */
const ENGLISH_SHARE = 0.15;

/** The English words have to be more than a stray mention. */
const ENGLISH_MINIMUM = 3;

/** The scripts that name one language on their own. */
const SCRIPTS: { pattern: RegExp; language: string }[] = [
  // Kana comes before Han: Japanese text is written with both.
  { pattern: /[぀-ゟ゠-ヿ]/, language: 'ja' },
  { pattern: /[가-힯ᄀ-ᇿ]/, language: 'ko' },
  { pattern: /[Ѐ-ӿ]/, language: 'ru' },
  { pattern: /[֐-׿]/, language: 'he' },
  { pattern: /[؀-ۿݐ-ݿ]/, language: 'ar' },
  { pattern: /[ऀ-ॿ]/, language: 'hi' },
  { pattern: /[฀-๿]/, language: 'th' },
  { pattern: /[一-鿿]/, language: 'zh' },
];

/**
 * The language a text is written in, when it can be told.
 *
 * Args:
 *    text: The text to look at.

 * Returns:
 *    The language code, or null when the text does not say clearly.
 */
export function detectSourceLanguage(text: string): string | null {
  const trimmed = text.trim();
  if (!trimmed) return null;

  // A script that belongs to one language settles it on its own.
  for (const { pattern, language } of SCRIPTS) {
    if (pattern.test(trimmed)) return language;
  }

  // Latin script: only English can be told apart, and only when enough of
  // the words are unmistakably English.
  const words = trimmed.toLowerCase().match(/[a-z]+/g) ?? [];
  if (words.length < ENGLISH_MINIMUM) return null;

  const english = new Set(words.filter((word) => ENGLISH_MARKERS.has(word)));
  if (english.size < ENGLISH_MINIMUM) return null;
  if (english.size / words.length < ENGLISH_SHARE) return null;

  return 'en';
}
