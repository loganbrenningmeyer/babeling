import { handleRoute, upstream, requestBody } from "@/lib/route-errors";
import { getBackendToken, getApiBaseUrl } from "@/lib/server-api";
import { NextResponse } from "next/server";

async function postHandler(req: Request) {
  const auth = await getBackendToken();
  if ("error" in auth) return auth.error;
  const { text, tgt_lang, arabic_source, include_word_timings, headword } = await requestBody(req);

  const base = getApiBaseUrl();
  if ("error" in base) return base.error;
  const { API_BASE_URL } = base;

  const res = await upstream(`${API_BASE_URL}/pronounce`, {
    signal: req.signal,
    method: "POST",
    headers: { Authorization: `Bearer ${auth.token}`, "Content-Type": "application/json" },
    body: JSON.stringify({
      text,
      tgt_lang,
      arabic_source: tgt_lang === "ar" ? arabic_source : undefined,
      headword: headword === true,
      include_word_timings: include_word_timings === true,
    }),
  });

  return new NextResponse(res.body, {
    headers: {
      "Content-Type": res.headers.get("Content-Type") ?? "application/octet-stream",
      "Cache-Control": "no-store",
    },
  });
}

export const POST = handleRoute(postHandler);
