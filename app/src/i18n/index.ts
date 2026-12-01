import i18n from 'i18next';
import LanguageDetector from 'i18next-browser-languagedetector';
import { initReactI18next } from 'react-i18next';
import en from './locales/en/translation.json';
import es from './locales/es/translation.json';
import fr from './locales/fr/translation.json';
import it from './locales/it/translation.json';
import ja from './locales/ja/translation.json';
import ko from './locales/ko/translation.json';
import ptBR from './locales/pt-BR/translation.json';
import zhCN from './locales/zh-CN/translation.json';
import zhTW from './locales/zh-TW/translation.json';

export const SUPPORTED_LANGUAGES = [
  { code: 'en', label: 'English' },
  { code: 'es', label: 'Español' },
  { code: 'pt-BR', label: 'Português (Brasil)' },
  { code: 'ja', label: '日本語' },
  { code: 'ko', label: '한국어' },
  { code: 'zh-CN', label: '简体中文' },
  { code: 'zh-TW', label: '繁體中文' },
  { code: 'fr', label: 'Français' },
  { code: 'it', label: 'Italiano' },
] as const;

export type LanguageCode = (typeof SUPPORTED_LANGUAGES)[number]['code'];

/**
 * Map a detected locale onto one of the languages the app ships.
 *
 * A Chinese system reports "zh-Hans-CN" or just "zh-Hans", and neither is the
 * "zh-CN" the app has a pack for -- without this the language falls through
 * to English even though the system asked for Chinese.  Portuguese is only
 * shipped in its Brazilian flavour.
 *
 * @param code The locale the system or the stored setting reports.
 *
 * @returns The language to use, or the code itself when nothing matches.
 */
function normalizeLocale(code: string): string {
  const lower = code.toLowerCase();
  if (lower.startsWith('zh')) {
    // Traditional and simplified Chinese are written differently, so they
    // need different packs.
    return /hant|tw|hk|mo/.test(lower) ? 'zh-TW' : 'zh-CN';
  }
  if (lower.startsWith('pt')) return 'pt-BR';
  const base = lower.split('-')[0];
  const match = SUPPORTED_LANGUAGES.find((lang) => lang.code.toLowerCase() === base);
  return match?.code ?? code;
}

const LANGUAGE_STORAGE_KEY = 'listenar:lang';
const LANGUAGE_REPAIR_KEY = 'listenar:lang:repaired';

/**
 * Repair a stored language the old detector put there by accident.
 *
 * The detector used to save whatever it fell back to, so a Chinese system
 * that matched no pack ended up with "en" stored -- and stayed English from
 * then on, no matter what the system said.  The system language wins over
 * that leftover, once.
 */
function repairStoredLanguage() {
  try {
    if (window.localStorage.getItem(LANGUAGE_REPAIR_KEY)) return;
    const stored = window.localStorage.getItem(LANGUAGE_STORAGE_KEY);
    const system = normalizeLocale(window.navigator.language);
    if (stored === 'en' && system !== 'en') {
      window.localStorage.setItem(LANGUAGE_STORAGE_KEY, system);
    }
    window.localStorage.setItem(LANGUAGE_REPAIR_KEY, '1');
  } catch {
    // A browser that refuses localStorage still gets the detected language.
  }
}

repairStoredLanguage();

i18n
  .use(LanguageDetector)
  .use(initReactI18next)
  .init({
    resources: {
      en: { translation: en },
      es: { translation: es },
      'pt-BR': { translation: ptBR },
      ja: { translation: ja },
      ko: { translation: ko },
      'zh-CN': { translation: zhCN },
      'zh-TW': { translation: zhTW },
      fr: { translation: fr },
      it: { translation: it },
    },
    fallbackLng: 'en',
    supportedLngs: SUPPORTED_LANGUAGES.map((l) => l.code),
    load: 'currentOnly',
    interpolation: { escapeValue: false },
    react: { useSuspense: false },
    detection: {
      order: ['localStorage', 'navigator'],
      lookupLocalStorage: LANGUAGE_STORAGE_KEY,
      caches: ['localStorage'],
      convertDetectedLanguage: normalizeLocale,
    },
  });

export default i18n;
