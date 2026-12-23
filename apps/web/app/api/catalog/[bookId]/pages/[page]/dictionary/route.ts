import { handleRoute, upstream } from "@/lib/route-errors";
import { getApiBaseUrl } from "@/lib/server-api";

// Signed-out lookup for a published page. No token and no caller-supplied text.
async function getHandler(
  req: Request,
  { params }: { params: Promise<{ bookId: string; page: string }> }
) {
  const base = getApiBaseUrl();
  if ("error" in base) return base.error;
  const { bookId, page } = await params;
  const { searchParams } = new URL(req.url);
  const reading = searchParams.get("reading");
  const reference = searchParams.get("reference");
  if (!reading || !reference || !/^[1-9]\d*$/.test(page))
    return new Response(null, { status: 400 });
  const query = new URLSearchParams({
    reading,
    reference,
    swapped: String(searchParams.get("swapped") !== "false"),
  });
  const response = await upstream(
    `${base.API_BASE_URL}/catalog/${encodeURIComponent(bookId)}/pages/${page}/dictionary?${query}`,
    { cache: "no-store", signal: req.signal }
  );
  return new Response(response.body, {
    status: response.status,
    headers: {
      "Content-Type": "application/json",
      "Cache-Control": response.ok ? "public, max-age=300" : "no-store",
    },
  });
}

export const GET = handleRoute(getHandler);
