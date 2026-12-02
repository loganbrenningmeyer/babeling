import { getApiBaseUrl, getBackendToken } from "@/lib/server-api";

export async function DELETE(
  _request: Request,
  { params }: { params: Promise<{ document_id: string }> },
) {
  const auth = await getBackendToken();
  if ("error" in auth) return auth.error;
  const api = getApiBaseUrl();
  if ("error" in api) return api.error;

  const { document_id } = await params;
  if (!/^\d+$/.test(document_id)) {
    return Response.json({ error: "Invalid document ID" }, { status: 400 });
  }
  return fetch(`${api.API_BASE_URL}/library/documents/${document_id}`, {
    method: "DELETE",
    headers: { Authorization: `Bearer ${auth.token}` },
  });
}
