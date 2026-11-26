/**
 * Read-along passages for voice cloning.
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
 * Chinese is the primary library: this fork is used mostly for Chinese
 * documents, and the passages have to be comfortable to read out loud. A few
 * of them carry a common English word (Voice box, App, WiFi, PDF, OK) on
 * purpose -- the documents being read are often mixed, and a sample that
 * touches both sets of rules gives the clone model more to work with. Those
 * English words are deliberately everyday ones, because the passages have to
 * stay easy to read aloud.
 *
 * The English passages are short and use plain words for the same reason.
 *
 * The library is bundled with the app: no network call, no API cost, works
 * offline and in web mode.
 */

import type { LanguageCode } from './languages';

/**
 * Chinese passages. The wording covers a spread of phonemes -- plosives,
 * fricatives, nasals and a few tones -- because a sample that only
 * exercises one sound produces a flatter clone.
 */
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
  '这次的产品代号还是叫 Voice box，名字想了好几天都没有定下来。',
  '说明书上写着先装 App，然后连上 WiFi，登录之后再按提示一步步操作就行。',
  '客户那边反馈说这个方案不错，让他们把签好的合同用 PDF 发过来就行。',
  '下雨了，出门记得带把伞，别忘了把电脑上的 OK 会议改到线上开。',
  '这本书我看了大半，讲的是怎么把复杂的事情拆成简单的一步一步去做。',
  '妈妈说外面降温了，让我出门多穿一件，别着凉了就不舒服。',
  '昨晚加班到很晚，今天早上差点睡过头，还好提前设好了闹钟。',
  '这家店的牛肉面特别好吃，汤很浓，面也很筋道，下次还想再来。',
];

/**
 * English passages. Short sentences, everyday words -- they have to be easy
 * to read aloud for someone whose first language is Chinese.
 */
const EN_PHRASES: readonly string[] = [
  'The meeting starts at three this afternoon.',
  'I bought a coffee on the way to work.',
  'Please close the door, we are recording a sample.',
  'The weather is nice today, so let us go for a walk.',
  'I finished the work and sent it to my email.',
  'This product is simple and easy to use.',
  'My name is Chen, and I work here.',
  'The train is coming, let us get on board.',
  'This map is good, but the paper is better.',
  'I think this is fine. Let us do it this way.',
  'She has a big dog and a small cat.',
  'We have about six more stops to go.',
];

/** Languages we ship read-along passages for. */
const PHRASES_BY_LANGUAGE: Partial<Record<LanguageCode, readonly string[]>> = {
  zh: ZH_PHRASES,
  en: EN_PHRASES,
};

/**
 * Language used when the profile language has no passages of its own.
 * Chinese, because that is the language most of the documents are in and the
 * one the passages are written to be comfortable to read.
 */
export const FALLBACK_PHRASE_LANGUAGE: LanguageCode = 'zh';

export function hasReferencePhrases(language: LanguageCode): boolean {
  return Boolean(PHRASES_BY_LANGUAGE[language]?.length);
}

/**
 * Pick a passage to read.
 *
 * `avoid` lets the caller ask for something different from what is currently
 * on screen, so "next passage" never returns the same one twice in a row.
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

/**
 * Interface language -> profile language.
 *
 * A new voice profile defaults to the language the interface is in: a
 * Chinese interface should not start off on an English profile, and that is
 * also what makes the read-along passage come up in Chinese.
 */
const UI_LANGUAGE_TO_PROFILE_LANGUAGE: Record<string, LanguageCode> = {
  en: 'en',
  es: 'es',
  fr: 'fr',
  it: 'it',
  ja: 'ja',
  ko: 'ko',
  pt: 'pt',
  zh: 'zh',
};

export function profileLanguageForUiLanguage(uiLanguage: string | undefined): LanguageCode {
  const base = (uiLanguage ?? 'zh').split('-')[0]?.toLowerCase() ?? 'zh';
  return UI_LANGUAGE_TO_PROFILE_LANGUAGE[base] ?? 'zh';
}
