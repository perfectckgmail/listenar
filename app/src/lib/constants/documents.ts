/**
 * The file types the reader can open.
 *
 * The list is shared by the file picker and by the drag-and-drop handler, so
 * a document dropped on the app is accepted exactly when the picker would
 * accept it.
 */
export const DOCUMENT_EXTENSIONS = [
  'md',
  'markdown',
  'txt',
  'text',
  'pdf',
  'docx',
  'doc',
  'pptx',
  'epub',
  'html',
  'htm',
  'rtf',
] as const;

/**
 * Tell whether a path points at a document the reader can open.
 *
 * @param path - The path of the file, as the operating system reports it.
 * @returns True when the extension is one the reader supports.
 */
export function isDocumentPath(path: string): boolean {
  const name = path.split(/[\\/]/).pop() ?? '';
  const extension = name.includes('.') ? name.split('.').pop()?.toLowerCase() : undefined;
  if (!extension) return false;
  return (DOCUMENT_EXTENSIONS as readonly string[]).includes(extension);
}
