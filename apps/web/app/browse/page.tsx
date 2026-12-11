import { headers } from "next/headers";
import { browserUiLanguage, isUiLang } from "@/app/i18n/locales";
import { messages } from "@/app/i18n/messages";
import { getApiBaseUrl, getInitialPreferences } from "@/lib/server-api";
import { displayGutenbergAuthor } from "../(protected)/browse/feature/types/gutendex";
import Catalog, { type Book } from "../(protected)/browse/Catalog";

export const dynamic = "force-dynamic";
export async function generateMetadata() {
  const [prefs, requestHeaders] = await Promise.all([getInitialPreferences(), headers()]);
  const locale = prefs?.uiLang && isUiLang(prefs.uiLang)
    ? prefs.uiLang
    : browserUiLanguage(requestHeaders.get("accept-language"));

  return { title: messages[locale].nav.browse };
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
