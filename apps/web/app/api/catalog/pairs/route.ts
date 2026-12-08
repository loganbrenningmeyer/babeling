import { getApiBaseUrl } from "@/lib/server-api";

export async function GET() {
  const base = getApiBaseUrl();
  if ("error" in base) return base.error;
  const response = await fetch(base.API_BASE_URL.replace(/\/$/, "") + "/catalog", { cache: "no-store" });
  if (!response.ok) return Response.json({ error: "Could not load the published language pairs" }, { status: response.status });

  const books: { id: string; editions: Record<string, { references: string[] }> }[] = await response.json();
  return Response.json(Object.fromEntries(books.map(book => [
    book.id,
    Object.entries(book.editions).flatMap(([reading, edition]) =>
      edition.references.map(reference => ({ reading, reference }))
    ),
  ])));
}
