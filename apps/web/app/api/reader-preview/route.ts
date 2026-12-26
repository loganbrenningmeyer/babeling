import { handleRoute, requestBody, upstream } from "@/lib/route-errors";

// Only the loopback-bound local HTTPS dev server can expose private review clips.
export const POST = handleRoute(async (req: Request) => {
  if (process.env.NODE_ENV !== "development" || process.env.BABELING_LOCAL_PROD_AUTH !== "1"
    || process.env.NEXT_PUBLIC_MFA_READER !== "1"
    || req.headers.get("host") !== "local.babeling.app"
    || req.headers.get("origin") !== "https://local.babeling.app") {
    return new Response(null, { status: 404 });
  }
  const body = await requestBody(req);
  const res = await upstream("http://127.0.0.1:8796/pronounce", {
    method: "POST", signal: req.signal, cache: "no-store",
    headers: { "Content-Type": "application/json", "X-Babeling-Preview": "reader" },
    body: JSON.stringify(body),
  }).catch(error => {
    // Next can abort with a framework-specific error when the reader moves on.
    if (req.signal.aborted) throw new DOMException("Preview canceled", "AbortError");
    throw error;
  });
  return new Response(res.body, { headers: { "Content-Type": "application/json", "Cache-Control": "no-store" } });
});
