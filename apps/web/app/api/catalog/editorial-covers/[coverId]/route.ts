import { handleRoute, upstream } from "@/lib/route-errors";
import { getApiBaseUrl } from "@/lib/server-api";

async function getHandler(
  _request: Request,
  { params }: { params: Promise<{ coverId: string }> },
) {
  const base = getApiBaseUrl();
  if ("error" in base) return base.error;

  const { coverId } = await params;
  const cover = await upstream(
    `${base.API_BASE_URL}/catalog/editorial-covers/${encodeURIComponent(coverId)}`,
    { cache: "no-store" },
  );
  const headers = new Headers();
  for (const name of ["content-type", "cache-control", "content-security-policy", "x-content-type-options"]) {
    const value = cover.headers.get(name);
    if (value) headers.set(name, value);
  }
  return new Response(cover.body, { status: cover.status, headers });
}

export const GET = handleRoute(getHandler);
