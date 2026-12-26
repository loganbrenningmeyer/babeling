import { handleRoute, upstream } from "@/lib/route-errors";
import { getApiBaseUrl, getBackendToken } from "@/lib/server-api";

// Voices recorded for a book, by language. Empty when it has none.
export const GET = handleRoute(async (req: Request, { params }: { params: Promise<{ book: string }> }) => {
  const auth = await getBackendToken();
  if ("error" in auth) return auth.error;
  const base = getApiBaseUrl();
  if ("error" in base) return base.error;
  const { book } = await params;
  const res = await upstream(`${base.API_BASE_URL}/catalog-audio/${encodeURIComponent(book)}`, {
    signal: req.signal, cache: "no-store", headers: { Authorization: `Bearer ${auth.token}` },
  });
  return new Response(res.body, { headers: { "Content-Type": "application/json", "Cache-Control": "no-store" } });
});
