import { NextResponse } from "next/server";
import { getBackendToken, getApiBaseUrl } from "@/lib/server-api";

// -------------------------
// GET: /api/library/documents/[document_id]/translations
// -- Gets user's translations for the given documentId
// -------------------------
export async function GET(
  _req: Request,
  { params }: { params: Promise<{ document_id: string }> },
) {
  // -------------------------
  // Get Clerk token / API url
  // -------------------------
  const authResult = await getBackendToken();
  if ("error" in authResult) return authResult.error;

  const baseUrlResult = getApiBaseUrl();
  if ("error" in baseUrlResult) return baseUrlResult.error;

  const { token } = authResult;
  const { API_BASE_URL } = baseUrlResult;

  // -------------------------
  // Get translations for given document_id
  // -------------------------
  const { document_id } = await params;

  const res = await fetch(`${API_BASE_URL}/library/documents/${document_id}/translations`, {
    method: "GET",
    headers: { Authorization: `Bearer ${token}` },
    cache: "no-store",
  });

  const data = await res.json();
  return NextResponse.json(data, { status: res.status });
}

async function changeTranslation(
  request: Request,
  { params }: { params: Promise<{ document_id: string }> },
) {
  const auth = await getBackendToken();
  if ("error" in auth) return auth.error;
  const api = getApiBaseUrl();
  if ("error" in api) return api.error;

  const { document_id } = await params;
  const tgtLang = new URL(request.url).searchParams.get("tgt_lang");
  if (!/^\d+$/.test(document_id) || !tgtLang) {
    return Response.json({ error: "Expected document ID and target language" }, { status: 400 });
  }
  // Target the reading position for one translation language.
  const query = new URLSearchParams({ tgt_lang: tgtLang });
  return fetch(`${api.API_BASE_URL}/library/documents/${document_id}/translations?${query}`, {
    method: request.method,
    headers: { Authorization: `Bearer ${auth.token}` },
  });
}

export { changeTranslation as DELETE, changeTranslation as POST };
