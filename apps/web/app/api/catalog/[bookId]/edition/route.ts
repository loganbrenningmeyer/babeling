import { getApiBaseUrl } from "@/lib/server-api";

export async function GET(_request: Request, { params }: { params: Promise<{ bookId: string }> }) {
  const base = getApiBaseUrl();
  if ("error" in base) return base.error;
  const { bookId } = await params;
  const result = await fetch(`${base.API_BASE_URL}/catalog/${encodeURIComponent(bookId)}/edition`, { cache: "no-store" });
  if (!result.ok) return new Response(null, { status: result.status });
  return Response.json(await result.json(), { headers: { "Cache-Control": "no-store" } });
}
