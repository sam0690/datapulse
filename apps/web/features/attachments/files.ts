export const ACCEPT = "image/png,image/jpeg,image/webp,image/heic,application/pdf";
export const MAX_BYTES = 25 * 1024 * 1024; // same limit as the API (files.MAX_BYTES)
const TYPES = new Set(ACCEPT.split(","));

export const mb = (n: number) => (n >= 1024 * 1024 ? `${(n / 1024 / 1024).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1024))} KB`);

/* Quick checks so people hear about a bad file before it is sent. The API checks again (type, size, magic bytes). */
export function checkFile(f: File): string | null {
  if (!TYPES.has(f.type)) return "Only PNG, JPEG, WebP, HEIC and PDF files.";
  if (f.size > MAX_BYTES) return `Over 25 MB (${mb(f.size)}).`;
  if (f.size === 0) return "The file is empty.";
  return null;
}
