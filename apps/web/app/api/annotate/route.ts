import { handleRoute, upstream, requestBody } from "@/lib/route-errors";
import { getBackendToken, getApiBaseUrl } from "@/lib/server-api";

async function postHandler(req: Request) {
  const auth = await getBackendToken();
  if ("error" in auth) return auth.error;
  const req_data = await requestBody(req);

  const base = getApiBaseUrl();
  if ("error" in base) return base.error;
  const { API_BASE_URL } = base;

  const res = await upstream(`${API_BASE_URL}/annotate`, {
    signal: req.signal,
    method: "POST",
    headers: { Authorization: `Bearer ${auth.token}`, "Content-Type": "application/json", Accept: req.headers.get("accept") ?? "application/json" },
    body: JSON.stringify(req_data),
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

export const POST = handleRoute(postHandler);
