/**
 * Where the project lives.
 *
 * Every link the app shows to the outside world points at these constants,
 * so moving the repository means editing this file and nothing else.
 */

export const REPO_OWNER = 'perfectckgmail';
export const REPO_NAME = 'listenar';

export const REPO_URL = `https://github.com/${REPO_OWNER}/${REPO_NAME}`;
export const DOCS_URL = `${REPO_URL}/tree/main/docs`;
export const ISSUES_URL = `${REPO_URL}/issues`;
export const RELEASES_URL = `${REPO_URL}/releases`;

/** The updater feed the packaged app reads, matching the Releases page. */
export const UPDATER_FEED_URL = `${REPO_URL}/releases/latest/download/latest.json`;
