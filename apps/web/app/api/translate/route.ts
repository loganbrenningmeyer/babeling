import { handleRoute, upstream, requestBody } from "@/lib/route-errors";
import { getBackendToken, getApiBaseUrl } from "@/lib/server-api";
import { NextResponse } from "next/server";

async function postHandler(req: Request) {
  const auth = await getBackendToken();
  if ("error" in auth) return auth.error;
  const { source_text, src_lang, tgt_lang } = await requestBody(req);

  const base = getApiBaseUrl();
  if ("error" in base) return base.error;
  const { API_BASE_URL } = base;

  const res = await upstream(`${API_BASE_URL}/translate`, {
    signal: req.signal,
    method: "POST",
    headers: { Authorization: `Bearer ${auth.token}`, "Content-Type": "application/json" },
    body: JSON.stringify({ source_text, src_lang, tgt_lang }),
  });

  if (!res.headers.get("content-type")?.includes("application/json")) {
    return NextResponse.json(
      { detail: "The translation service could not complete the request. Please retry." },
      { status: 502 },
    );
  }
  return new Response(res.body, {
    status: res.status,
    headers: { "Content-Type": "application/json" },
  });
}

export const POST = handleRoute(postHandler);
