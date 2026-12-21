import { PROXY_BODY_LIMIT, PROXY_FILE_LIMIT, uploadSizeDetail } from "@/lib/uploadLimits";
import { upstream } from "@/lib/route-errors";
import { getApiBaseUrl, getBackendToken } from "@/lib/server-api";

export async function forwardUpload(req: Request, action: "browse" | "pdf-preview") {
  const auth = await getBackendToken();
  if ("error" in auth) return auth.error;
  const base = getApiBaseUrl();
  if ("error" in base) return base.error;

  if (Number(req.headers.get("content-length")) > PROXY_BODY_LIMIT) {
    return Response.json({ detail: "Multipart request exceeds 26 MiB" }, { status: 413 });
  }
  const form = await req.formData().catch(() => null);
  const file = form?.get("file");
  if (!(file instanceof File)) {
    return Response.json({ detail: "Expected an uploaded file" }, { status: 400 });
  }
  if (file.size > PROXY_FILE_LIMIT) {
    return Response.json({ detail: uploadSizeDetail(file.size) }, { status: 413 });
  }
  const response = await upstream(`${base.API_BASE_URL}/documents/${action}`, {
    method: "POST",
    headers: { Authorization: `Bearer ${auth.token}` },
    body: form,
    signal: req.signal,
  });
  return new Response(response.body, {
    status: response.status,
    headers: { "Content-Type": "application/json", "Cache-Control": "private, no-store" },
  });
}
