import { handleRoute, upstream } from "@/lib/route-errors";
import { getApiBaseUrl } from "@/lib/server-api";

async function getHandler() {
  const base = getApiBaseUrl();
  if ("error" in base) return base.error;
  const response = await upstream(base.API_BASE_URL.replace(/\/$/, "") + "/catalog", { cache: "no-store" });

  const books: { id: string; editions: Record<string, { references: string[] }> }[] = await response.json();
  return Response.json(Object.fromEntries(books.map(book => [
    book.id,
    Object.entries(book.editions).flatMap(([reading, edition]) =>
      edition.references.map(reference => ({ reading, reference }))
    ),
  ])));
}

export const GET = handleRoute(getHandler);
