import { getServerMessages } from "@/app/i18n/serverMessages";
import { getApiBaseUrl } from "@/lib/server-api";
import { displayGutenbergAuthor } from "../(protected)/browse/feature/types/gutendex";
import Catalog, { type Book } from "../(protected)/browse/Catalog";

export const dynamic = "force-dynamic";
export async function generateMetadata() {
  return { title: (await getServerMessages()).nav.browse };
}

export default async function Page({ searchParams }: { searchParams: Promise<{ input?: string; book?: string }> }) {
  const { input, book: bookId } = await searchParams;
  const initialInput = input === "paste" || input === "find" ? input : undefined;
  const base = getApiBaseUrl();
  if ("error" in base) throw new Error("The reader API is not configured.");
  const res = await fetch(`${base.API_BASE_URL}/catalog`, {
    cache: "no-store",
  });
  if (!res.ok) throw new Error("Could not load the published catalog.");
  const books: Omit<Book, "authorSortName">[] = await res.json();
  const initialBookId = !initialInput && books.some(book => book.id === bookId) ? bookId : undefined;
  return <Catalog key={initialBookId ?? initialInput ?? "catalog"} initialInput={initialInput} initialBookId={initialBookId} books={books.map(book => ({
    ...book,
    authorSortName: book.author,
    author: displayGutenbergAuthor(book.author),
  }))} />;
}
