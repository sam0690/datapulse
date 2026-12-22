import { api } from "@/lib/api/client";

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

/* presign -> PUT straight to storage (B2 in production) -> complete (INC-8, §13.9). Returns an error message or null. */
export async function uploadFile(entityId: string, file: File, entityType: "incident" = "incident"): Promise<string | null> {
  const p = await api.POST("/api/v1/attachments/presign", {
    body: { entity_type: entityType, entity_id: entityId, filename: file.name, content_type: file.type, size_bytes: file.size },
  });
  if (!p.data) return ((p.error as { detail?: string })?.detail) ?? "Could not start the upload.";
  const put = await fetch(p.data.upload_url, { method: "PUT", headers: p.data.headers, body: file }).catch(() => null);
  if (!put?.ok) return "The upload to storage failed. If this keeps happening, ask an admin to check the storage CORS settings.";
  const c = await api.POST("/api/v1/attachments/complete", { body: { attachment_id: p.data.attachment_id } });
  return c.data ? null : ((c.error as { detail?: string })?.detail ?? "Could not finish the upload.");
}
