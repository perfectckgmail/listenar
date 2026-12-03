import i18n from '@/i18n';

/**
 * The failure codes the backend attaches to a model download.
 *
 * Keep these in sync with `backend/utils/model_errors.py` and the
 * `models.problems.errors` block of the translation bundles.
 */
const ERROR_CODE_KEYS: Record<string, string> = {
  disk_full: 'models.problems.errors.diskFull',
  weights_incomplete: 'models.problems.errors.weightsIncomplete',
  connection: 'models.problems.errors.connection',
};

/**
 * Turn a failed download into the message the user should read.
 *
 * The backend classifies a failure and ships a stable code next to the raw
 * error text. The code is what gets localized — the raw text is the
 * transformers wording, which can point at the wrong cause entirely (a
 * download that died on a dropped connection used to be reported as a missing
 * TensorFlow checkpoint). The raw text is only used for failures the backend
 * could not classify.
 *
 * @param error The raw error text from the backend.
 * @param errorCode The stable code the backend classified the failure with.
 *
 * @returns A localized message, or the raw error text as a fallback.
 */
export function modelErrorMessage(error?: string, errorCode?: string): string {
  if (errorCode) {
    const key = ERROR_CODE_KEYS[errorCode];
    if (key) {
      const translated = i18n.t(key);
      // i18next echoes the key back when a bundle is missing the entry.
      if (translated && translated !== key) return translated;
    }
  }
  return error || i18n.t('models.problems.errors.unknown');
}
