/**
 * Naming and eligibility rules for the voice archive.
 *
 * A voice archive is the `.listenar.zip` file a user carries to the other
 * machine. The name of that file is what they see in the file dialog, so it
 * has to survive a Chinese voice name instead of collapsing into a row of
 * dashes.
 */

/** Characters that may not appear in a file name on the platforms we ship to. */
const PATH_UNSAFE = /[/\\:*?"<>|]/g;

/** A run of whitespace, collapsed into a single space. */
const WHITESPACE = /\s+/g;

/** A run of dashes, collapsed into one. */
const DASHES = /-{2,}/g;

/** Leading and trailing dashes, dots and spaces, which Windows dislikes. */
const EDGE = /^[\s.-]+|[\s.-]+$/g;

/** How much of the voice name the file name may carry. */
const NAME_BUDGET = 60;

/**
 * Build the file name a voice archive is saved under.
 *
 * Chinese characters are kept, because a voice is usually named in the
 * language the user speaks. Everything a file system may object to becomes a
 * dash, and a name that is left empty falls back to a plain word so the
 * archive is never called `profile-.listenar.zip`.
 *
 * @param profileName The name of the voice.
 *
 * @returns The file name, ending in `.listenar.zip`.
 */
export function buildVoiceArchiveName(profileName: string): string {
  const cleaned = profileName
    .replace(PATH_UNSAFE, '-')
    .replace(WHITESPACE, ' ')
    .replace(DASHES, '-')
    .replace(EDGE, '')
    .slice(0, NAME_BUDGET)
    .replace(EDGE, '');

  return `profile-${cleaned || 'voice'}.listenar.zip`;
}

/** The part of a voice profile the archive rules need. */
export interface ExportableVoice {
  voice_type?: string | null;
  sample_count?: number | null;
}

/**
 * Whether a voice has anything to carry to the other machine.
 *
 * A cloned voice is made of its reference audio, so it needs at least one
 * sample. A preset or a designed voice is described by its metadata alone and
 * travels without any audio.
 *
 * @param profile The voice profile.
 *
 * @returns Whether the voice can be exported.
 */
export function canExportVoice(profile: ExportableVoice): boolean {
  if ((profile.voice_type ?? 'cloned') !== 'cloned') {
    return true;
  }
  return (profile.sample_count ?? 0) > 0;
}
