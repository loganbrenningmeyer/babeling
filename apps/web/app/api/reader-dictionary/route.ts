import { getApiBaseUrl, getBackendToken } from "@/lib/server-api";

export async function POST(req: Request) {
  const auth = await getBackendToken();
  if ("error" in auth) return auth.error;
  const base = getApiBaseUrl();
  if ("error" in base) return base.error;
  const { searchParams } = new URL(req.url);
  const lang = searchParams.get("lang");
  const reference = searchParams.get("reference");
  if (!lang || !reference) return new Response(null, { status: 400 });
  const query = new URLSearchParams({ lang, reference });
  const response = await fetch(
    `${base.API_BASE_URL}/reader-dictionary?${query}`,
    {
      method: "POST",
      headers: {
        Authorization: `Bearer ${auth.token}`,
        "Content-Type": "application/json",
      },
      body: await req.text(),
      cache: "no-store",
      signal: req.signal,
    }
  );
  return new Response(response.body, {
    status: response.status,
    headers: {
      "Content-Type": "application/json",
      "Cache-Control": "private, no-store",
    },
  });
}
