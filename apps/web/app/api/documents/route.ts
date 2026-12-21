import { handleRoute, upstream, requestBody } from "@/lib/route-errors";
import { NextResponse } from "next/server";
import { getBackendToken, getApiBaseUrl } from "@/lib/server-api";


// -------------------------
// GET: /api/documents?document_id={id}
// -- Load saved document
// -------------------------
async function getHandler(req: Request) {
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
  // Get saved Document by ID
  // -------------------------
  const url = new URL(req.url);
  const documentId = url.searchParams.get("document_id");

  if (!documentId || !/^[1-9]\d*$/.test(documentId)) return new Response(null, { status: 400 });
  const endpoint = new URL(`${API_BASE_URL}/documents/${documentId}`);
  const number = url.searchParams.get("page_number");
  if (number !== null) endpoint.searchParams.set("page_number", number);

  const res = await upstream(endpoint, {
    signal: req.signal,
    method: "GET",
    headers: { Authorization: `Bearer ${token}` },
    cache: "no-store",
  });

  const data = await res.json();
  return NextResponse.json(data, { status: res.status }); 
}

// -------------------------
// POST: /api/documents/
// -- Save raw text as Document to database
// -------------------------
async function postHandler(req: Request) {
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
  // Split document pages / save to database
  // -------------------------
  const { title, src_lang, text } = await requestBody(req);

  const res = await upstream(`${API_BASE_URL}/documents`, {
    signal: req.signal,
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify({
      title,
      src_lang,
      text,
    }),
  });

  const data = await res.json();

  return NextResponse.json(data, { status: res.status });
}

async function patchHandler(req: Request) {
  const auth = await getBackendToken();
  if ("error" in auth) return auth.error;
  const base = getApiBaseUrl();
  if ("error" in base) return base.error;

  const id = new URL(req.url).searchParams.get("document_id");
  // Accept null as a request to clear the saved direction override.
  const body = await req.json().catch(() => null);
  if (!id || !/^[1-9]\d*$/.test(id) ||
      (body?.study_original !== null && typeof body?.study_original !== "boolean")) {
    return NextResponse.json({ error: "Invalid document study direction" }, { status: 400 });
  }
  await upstream(`${base.API_BASE_URL}/documents/${id}/study_direction`, {
    method: "PATCH",
    headers: { Authorization: `Bearer ${auth.token}`, "Content-Type": "application/json" },
    body: JSON.stringify({ study_original: body.study_original, tgt_lang: body.tgt_lang }),
  });
  return new Response(null, { status: 204 });
}

export const GET = handleRoute(getHandler);
export const POST = handleRoute(postHandler);
export const PATCH = handleRoute(patchHandler);
