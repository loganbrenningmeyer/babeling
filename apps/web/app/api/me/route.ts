import { handleRoute, upstream } from "@/lib/route-errors";
import { getApiBaseUrl, getBackendToken } from "@/lib/server-api";

async function getHandler(req: Request) {
  const auth = await getBackendToken();
  if ("error" in auth) return auth.error;
  const base = getApiBaseUrl();
  if ("error" in base) return base.error;

  const response = await upstream(`${base.API_BASE_URL}/me`, {
    headers: { Authorization: `Bearer ${auth.token}` },
    cache: "no-store",
    signal: req.signal,
  });
  return new Response(response.body, {
    status: response.status,
    headers: { "Content-Type": "application/json", "Cache-Control": "private, no-store" },
  });
}

export const GET = handleRoute(getHandler);
