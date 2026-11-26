/**
 * Read-along phrases for voice cloning.
 *
 * When the user records a sample, the app hands them a fixed passage to read.
 * That does three things at once:
 *
 * 1. The user never has to think of something to say.
 * 2. The transcript and the audio describe the same content, so the clone
 *    model can align them (that is what `reference_text` is for).
 * 3. Every sample covers a comparable amount of speech, so 10-20 second
 *    recordings stay comparable in quality.
 *
 * Phrases are chosen to cover a spread of phonemes -- plosives, fricatives,
 * nasals and a few tones -- because a sample that only exercises one sound
 * produces a flatter clone.
 *
 * The library is bundled with the app: no network call, no API cost, works
 * offline and in web mode.
 */

import type { LanguageCode } from './languages';

/** Longest passage we are willing to show; keeps the sample near 30 seconds. */
export const MAX_REFERENCE_PHRASE_LENGTH = 200;

const ZH_PHRASES: readonly string[] = [
  '今天的会议改到下午三点，麻烦大家把手上的进度先同步一下。',
  '这款新产品的包装设计已经定稿了，外观简洁大方，拿到货架上很显眼。',
  '我刚才在楼下买了一杯咖啡，顺便把明天开会要用的资料也打印好了。',
  '人工智能正在慢慢改变我们工作和生活的样子，值得花点时间认真了解一下。',
  '他说的那句话我一直记着：慢一点，反而能走得更远一些。',
  '这个季度的销售数据比上个季度增长了百分之十二，比预期还要好一些。',
  '请把门轻轻关上，会议室里这会儿正在做录音测试，声音不能漏出去。',
  '周末我们去郊外走走吧，听说山上的枫叶已经红了一片，景色应该很好看。',
  '这道红烧肉做得不错，火候刚刚好，筷子一碰就散开了，入口特别的香。',
  '从这一站到终点站大概还有六站，地铁上人多的话差不多要二十分钟左右。',
  '他把桌上的文件一份一份整理好，确认没有遗漏之后，就发到了我的邮箱里。',
  '春天到了，窗外那排樱花都开了，风一吹就落下来满地都是粉色的花瓣。',
];

const EN_PHRASES: readonly string[] = [
  'The meeting has been moved to three o\'clock this afternoon, so please update your calendars.',
  'I bought a coffee downstairs and printed the documents we need for tomorrow\'s session.',
  'Artificial intelligence is quietly changing the way we work and live every single day.',
  'There is a sentence I keep coming back to: going slowly often gets you much further.',
  'Sales in this quarter came in twelve percent above what we had expected going in.',
  'Please close the door gently, we are recording an audio sample in the meeting room.',
  'Let us go for a hike this weekend; the maple leaves up on the hill are turning red.',
  'The braised pork turned out beautifully, the heat was just right and it fell apart.',
  'There are about six more stops from here, so call it twenty minutes on a crowded train.',
  'He finished organizing all the papers, checked that nothing was missing, and sent them over.',
  'Spring is finally here, and the cherry blossoms outside are in full bloom right now.',
  'Could you tell me how to get to the nearest subway station from this building?',
];

/** Languages we ship read-along passages for. */
const PHRASES_BY_LANGUAGE: Partial<Record<LanguageCode, readonly string[]>> = {
  zh: ZH_PHRASES,
  en: EN_PHRASES,
};

/** Language used when the profile language has no passages of its own. */
export const FALLBACK_PHRASE_LANGUAGE: LanguageCode = 'en';

export function hasReferencePhrases(language: LanguageCode): boolean {
  return Boolean(PHRASES_BY_LANGUAGE[language]?.length);
}

/**
 * Pick a passage to read.
 *
 * `avoid` lets the caller ask for something different from what is currently
 * on screen, so "next phrase" never returns the same one twice in a row.
 */
export function pickReferencePhrase(
  language: LanguageCode,
  avoid?: string,
  random: () => number = Math.random,
): string {
  const pool = PHRASES_BY_LANGUAGE[language] ?? PHRASES_BY_LANGUAGE[FALLBACK_PHRASE_LANGUAGE] ?? [];
  if (pool.length === 0) return '';
  if (pool.length === 1) return pool[0];

  let index = Math.floor(random() * pool.length);
  if (avoid && pool[index] === avoid) {
    index = (index + 1) % pool.length;
  }
  return pool[index] ?? pool[0];
}
