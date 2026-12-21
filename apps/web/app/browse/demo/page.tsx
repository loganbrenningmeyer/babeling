import { loadCatalog } from "@/lib/catalog";
import { Recovery } from "@/components/Recovery";
import { displayGutenbergAuthor } from "../../(protected)/browse/feature/types/gutendex";
import Catalog from "./Catalog";

export const dynamic = "force-dynamic";
export async function generateMetadata() {
  return { title: "Browse demo", robots: { index: false } };
}

export default async function Page({ searchParams }: { searchParams: Promise<{ input?: string; book?: string }> }) {
  const { input, book: bookId } = await searchParams;
  const initialInput = input === "paste" || input === "find" ? input : undefined;
  const books = await loadCatalog();
  if (!books) return <Recovery reason="catalog" />;
  const initialBookId = !initialInput && books.some(book => book.id === bookId) ? bookId : undefined;
  return <Catalog key={initialBookId ?? initialInput ?? "catalog"} initialInput={initialInput} initialBookId={initialBookId} books={books.map(book => ({
    ...book,
    authorSortName: book.author,
    author: displayGutenbergAuthor(book.author),
  }))} />;
}
