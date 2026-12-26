import { handleRoute, requestBody, upstream } from "@/lib/route-errors";
import { getApiBaseUrl, getBackendToken } from "@/lib/server-api";

// Recorded speech for one exact selection on a catalog page. 422 means there is
// no recording and the reader should use live speech.
export const POST = handleRoute(async (req: Request) => {
  const auth = await getBackendToken();
  if ("error" in auth) return auth.error;
  const base = getApiBaseUrl();
  if ("error" in base) return base.error;
  const { book, page, lang, scope, tokens, text, voice } = await requestBody(req);
  const res = await upstream(`${base.API_BASE_URL}/catalog-audio`, {
    method: "POST", signal: req.signal, cache: "no-store",
    headers: { Authorization: `Bearer ${auth.token}`, "Content-Type": "application/json" },
    body: JSON.stringify({ book, page, lang, scope, tokens, text, voice }),
  });
  return new Response(res.body, { headers: { "Content-Type": "application/json", "Cache-Control": "no-store" } });
});
