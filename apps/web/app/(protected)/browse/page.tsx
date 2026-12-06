import { headers } from "next/headers";
import { browserUiLanguage, isUiLang } from "@/app/i18n/locales";
import { messages } from "@/app/i18n/messages";
import { getApiBaseUrl, getInitialPreferences } from "@/lib/server-api";
import { displayGutenbergAuthor } from "./feature/types/gutendex";
import Catalog, { type Book } from "./Catalog";

export const dynamic = "force-dynamic";
export async function generateMetadata() {
  const [prefs, requestHeaders] = await Promise.all([getInitialPreferences(), headers()]);
  const locale = prefs?.uiLang && isUiLang(prefs.uiLang)
    ? prefs.uiLang
    : browserUiLanguage(requestHeaders.get("accept-language"));

  return { title: `${messages[locale].nav.browse} · Babeling` };
}

export default async function Page() {
  const base = getApiBaseUrl();
  if ("error" in base) throw new Error("The reader API is not configured.");
  const res = await fetch(`${base.API_BASE_URL}/catalog`, {
    cache: "no-store",
  });
  if (!res.ok) throw new Error("Could not load the published catalog.");
  const books: Omit<Book, "authorSortName">[] = await res.json();
  return <Catalog books={books.map(book => ({
    ...book,
    authorSortName: book.author,
    author: displayGutenbergAuthor(book.author),
  }))} />;
}
