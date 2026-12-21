import { handleRoute, upstream, requestBody } from "@/lib/route-errors";
import { NextResponse } from "next/server";
import { getBackendToken, getApiBaseUrl } from "@/lib/server-api";


// -------------------------
// GET: /api/page_translation
// -- Load page translation for source/target language pair
// -------------------------
async function loadPage(req: Request) {
  const authResult = await getBackendToken();
  if ("error" in authResult) return authResult.error;

  const baseUrlResult = getApiBaseUrl();
  if ("error" in baseUrlResult) return baseUrlResult.error;

  const { token } = authResult;
  const { API_BASE_URL } = baseUrlResult;

  // -------------------------
  // Load params from URL
  // -------------------------
  const url = new URL(req.url);
  const documentPageId = url.searchParams.get("document_page_id");
  const srcLang = url.searchParams.get("src_lang");
  const tgtLang = url.searchParams.get("tgt_lang");

  if (!documentPageId || !srcLang || !tgtLang) {
    return NextResponse.json(
      { error: "Missing required fields" },
      { status: 400 }
    );
  }

  // -------------------------
  // Set backend API URL params
  // -------------------------
  const backendUrl = new URL(`${API_BASE_URL}/page_translations`);
  backendUrl.searchParams.set("document_page_id", documentPageId);
  if (req.method === "PUT" && url.searchParams.get("force") === "true") {
    backendUrl.searchParams.set("force", "true");
  }
  backendUrl.searchParams.set("src_lang", srcLang);
  backendUrl.searchParams.set("tgt_lang", tgtLang);

  // -------------------------
  // Load page translation
  // -------------------------
  const res = await upstream(backendUrl.toString(), {
    // PATCH can refresh stored alignment. GET is the normal cached-page lookup.
    signal: req.signal,
    method: req.method,
    headers: {
      Authorization: `Bearer ${token}`,
      Accept: req.headers.get("accept") ?? "application/json",
    },
    cache: "no-store",
  });

  return new Response(res.body, {
    status: res.status,
    headers: {
      "Content-Type": res.headers.get("content-type") ?? "application/json",
      "Cache-Control": "no-store, no-transform",
      "X-Accel-Buffering": "no",
    },
  });
}



// -------------------------
// POST: /api/page_translations
// -- Save page translation for source/target language pair
// -------------------------
async function postHandler(req: Request) {
  const authResult = await getBackendToken();
  if ("error" in authResult) return authResult.error;

  const baseUrlResult = getApiBaseUrl();
  if ("error" in baseUrlResult) return baseUrlResult.error;

  const { token } = authResult;
  const { API_BASE_URL } = baseUrlResult;

  const {
    document_page_id,
    src_lang,
    tgt_lang,
    translated_text,
    alignment_data,
  } = await requestBody(req);

  if (
    !document_page_id ||
    !src_lang ||
    !tgt_lang ||
    !translated_text ||
    !alignment_data
  ) {
    return NextResponse.json(
      { error: "Missing required fields" },
      { status: 400 }
    );
  }

  // -------------------------
  // Save page translation
  // -------------------------
  const res = await upstream(`${API_BASE_URL}/page_translations`, {
    signal: req.signal,
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify({
      document_page_id,
      src_lang,
      tgt_lang,
      translated_text,
      alignment_data,
    }),
  });

  const data = await res.json();
  return NextResponse.json(data, { status: res.status });
}

export const POST = handleRoute(postHandler);
export const GET = handleRoute(loadPage);
export const PATCH = handleRoute(loadPage);
export const PUT = handleRoute(loadPage);
