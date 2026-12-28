import { api } from "@/lib/api/client";
import { apiPaths } from "@/lib/api/paths";
import { problemDetail } from "@/lib/api/unwrap";

export const attachmentService = {
  list: (entity_id: string) => api.GET(apiPaths.attachments.list, { params: { query: { entity_type: "incident", entity_id } } }),
  download: (attachment_id: string) => api.GET(apiPaths.attachments.download, { params: { path: { attachment_id } } }),
  thumb: (attachment_id: string) => api.GET(apiPaths.attachments.download, { params: { path: { attachment_id }, query: { thumb: "1" } } }),
  remove: (attachment_id: string) => api.DELETE(apiPaths.attachments.detail, { params: { path: { attachment_id } } }),
};

/* presign -> PUT straight to storage (B2 in production) -> complete (INC-8, §13.9). Returns an error message or null. */
export async function uploadFile(entityId: string, file: File, entityType: "incident" = "incident"): Promise<string | null> {
  const p = await api.POST(apiPaths.attachments.presign, {
    body: { entity_type: entityType, entity_id: entityId, filename: file.name, content_type: file.type, size_bytes: file.size },
  });
  if (!p.data) return problemDetail(p.error, "Could not start the upload.");
  const put = await fetch(p.data.upload_url, { method: "PUT", headers: p.data.headers, body: file }).catch(() => null);
  if (!put?.ok) return "The upload to storage failed. If this keeps happening, ask an admin to check the storage CORS settings.";
  const c = await api.POST(apiPaths.attachments.complete, { body: { attachment_id: p.data.attachment_id } });
  return c.data ? null : problemDetail(c.error, "Could not finish the upload.");
}
