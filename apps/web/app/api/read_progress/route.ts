import { handleRoute, upstream, requestBody } from "@/lib/route-errors";
import { NextResponse } from "next/server";
import { getBackendToken, getApiBaseUrl } from "@/lib/server-api";

// -------------------------
// POST: /api/read_progress
// -- Save reading progress for a user/document/tgt_lang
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

  const { document_id, tgt_lang, current_page_number, create_only } = await requestBody(req);

  // Check the request fields here / the API checks the page against the document length.
  if (
    !document_id ||
    !tgt_lang ||
    !current_page_number ||
    !Number.isFinite(Number(document_id)) ||
    !Number.isFinite(Number(current_page_number))
  ) {
    return NextResponse.json(
      { error: "Missing required fields" },
      { status: 400 }
    );
  }

  const res = await upstream(`${API_BASE_URL}/read_progress`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify({
      document_id,
      tgt_lang,
      current_page_number,
      create_only,
    }),
    cache: "no-store",
  });
  return NextResponse.json(await res.json(), { status: res.status });
}

export const POST = handleRoute(postHandler);
