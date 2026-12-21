import { handleRoute, upstream } from "@/lib/route-errors";
import { getApiBaseUrl } from "@/lib/server-api";

async function getHandler(
  _request: Request,
  { params }: { params: Promise<{ bookId: string; reading: string; id: string }> },
) {
  const base = getApiBaseUrl();
  if ("error" in base) return base.error;

  const { bookId, reading, id } = await params;
  const cover = await upstream(
    `${base.API_BASE_URL}/catalog/${encodeURIComponent(bookId)}/editions/${encodeURIComponent(reading)}/images/${encodeURIComponent(id)}`,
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
