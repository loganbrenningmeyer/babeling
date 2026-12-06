import { getApiBaseUrl, getBackendToken } from "@/lib/server-api";

export async function GET() {
  const auth = await getBackendToken();
  if ("error" in auth) return auth.error;
  const base = getApiBaseUrl();
  if ("error" in base) return base.error;
  const response = await fetch(`${base.API_BASE_URL}/catalog/library`, {
    headers: { Authorization: `Bearer ${auth.token}` },
    cache: "no-store",
  });
  return new Response(response.body, {
    status: response.status,
    headers: { "Content-Type": "application/json", "Cache-Control": "private, no-store" },
  });
}
