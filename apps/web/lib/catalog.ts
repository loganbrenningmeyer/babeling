import type { Book } from "@/app/(protected)/browse/Catalog";
import { getApiBaseUrl } from "./server-api";

export async function loadCatalog(cached = false) {
  const base = getApiBaseUrl();
  if ("error" in base) return null;
  try {
    const response = await fetch(base.API_BASE_URL + "/catalog", {
      ...(cached ? { next: { revalidate: 300 } } : { cache: "no-store" }),
      signal: AbortSignal.timeout(15000),
    });
    if (!response.ok) return null;
    const books: Omit<Book, "authorSortName">[] = await response.json();
    if (!Array.isArray(books) || !books.every(book =>
      typeof book.id === "string" && typeof book.author === "string" &&
      Array.isArray(book.genres) && book.genres.every(label => typeof label === "string") &&
      book.editions && Object.keys(book.editions).length && Object.values(book.editions).every(edition =>
        typeof edition.title === "string" && Number.isSafeInteger(edition.totalPages) &&
        Array.isArray(edition.references) &&
        edition.references.every(lang => typeof lang === "string")))) return null;
    return books.map(book => ({ ...book, authorSortName: book.author }));
  } catch {
    return null;
  }
}
