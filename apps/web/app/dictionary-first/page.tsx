import { loadCatalog } from "@/lib/catalog";
import { Recovery } from "@/components/Recovery";
import { notFound } from "next/navigation";
import { getApiBaseUrl } from "@/lib/server-api";
import type { PublishedPage } from "@/app/read/[book]/GuestReader";
import { dictionaryRequest } from "@/app/(protected)/documents/feature/lib/dictionaryPage";
import Reader from "./Reader";

export const metadata = { title: "Dictionary first · Babeling" };
const lupin = "arsene-lupin-gentleman-cambrioleur";

export default async function Page({
  searchParams,
}: {
  searchParams: Promise<{
    book?: string;
    reading?: string;
    reference?: string;
    page?: string;
  }>;
}) {
  if (process.env.NODE_ENV !== "development") notFound();
  const base = getApiBaseUrl();
  if ("error" in base) return <Recovery reason="catalog" />;
  const query = await searchParams;
  const books = await loadCatalog(true);
  if (!books) return <Recovery reason="catalog" />;
  const book = books.find((b) => b.id === (query.book ?? lupin));
  if (!book) notFound();
  const reading = query.reading ?? "fr";
  const reference = query.reference ?? "en";
  const edition = book.editions[reading];
  if (!edition?.references.includes(reference)) notFound();
  const page = Number(
    query.page ?? (book.id === lupin && reading === "fr" ? 11 : 1)
  );
  if (!Number.isSafeInteger(page) || page < 1 || page > edition.totalPages)
    notFound();
  const pair = new URLSearchParams({ reading, reference });
  const res = await fetch(
    `${base.API_BASE_URL}/catalog/${book.id}/pages/${page}?${pair}`,
    { cache: "no-store", signal: AbortSignal.timeout(15000) }
  ).catch(() => null);
  if (!res?.ok) return <Recovery reason="book" />;
  const data: PublishedPage | null = await res.json().catch(() => null);
  if (!data) return <Recovery reason="book" />;
  const alignment = data.alignment;
  const batch =
    alignment &&
    (await fetch(
      `${base.API_BASE_URL}/dictionary/reader-preview?lang=${reading}&reference=${reference}`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(dictionaryRequest(alignment, true)),
        cache: "no-store", signal: AbortSignal.timeout(15000),
      }
    ).catch(() => null));
  return (
    <Reader
      key={book.id + pair + page}
      books={books}
      book={book}
      reading={reading}
      reference={reference}
      page={page}
      alignment={alignment}
      entries={batch?.ok ? await batch.json().catch(() => null) : null}
    />
  );
}
