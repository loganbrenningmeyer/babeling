import { getApiBaseUrl, getBackendToken } from "@/lib/server-api";

async function updateLibraryDocument(
  request: Request,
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
    method: request.method,
    headers: { Authorization: `Bearer ${auth.token}`, "Content-Type": "application/json" },
    body: request.method === "PATCH" ? await request.text() : undefined,
  });
}

export { updateLibraryDocument as DELETE, updateLibraryDocument as PATCH };
