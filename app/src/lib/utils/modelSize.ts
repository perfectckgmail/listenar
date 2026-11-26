/**
 * Human-readable size for a model cache entry.
 *
 * The backend reports model sizes in megabytes, so anything past 1024 MB
 * reads better in gigabytes.
 */
export function formatModelSize(sizeMb?: number): string {
  if (sizeMb === undefined || sizeMb === null) return '';
  if (sizeMb < 1024) return `${sizeMb.toFixed(1)} MB`;
  return `${(sizeMb / 1024).toFixed(2)} GB`;
}
